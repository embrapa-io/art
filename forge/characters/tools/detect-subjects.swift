// Primeira etapa de build-characters.sh: lê uma prancha 3×2 de poses de um personagem e, com o Vision do macOS (nada a
// instalar), grava ao lado da saída:
//   <persona>-mask.png  máscara do personagem, em tons de cinza, do tamanho da prancha. Quando a prancha já tem canal alfa
//                       de verdade, a máscara é o próprio alfa; quando o fundo xadrez está pintado na imagem (falsa
//                       transparência, sem alfa), a máscara vem do VNGenerateForegroundInstanceMaskRequest, célula a célula.
//   <persona>-faces.json rosto de cada célula (centro e altura em pixels da célula, origem em cima), na ordem da prancha.
// Uso: swift detect-subjects.swift <prancha.png> <persona> <pasta de saída>
import AppKit
import CoreImage
import ImageIO
import UniformTypeIdentifiers
import Vision

let args = CommandLine.arguments
guard args.count == 4 else { fatalError("uso: detect-subjects.swift <prancha.png> <persona> <pasta de saída>") }
let sheetURL = URL(fileURLWithPath: args[1])
let persona = args[2]
let outDir = URL(fileURLWithPath: args[3])

guard let source = CGImageSourceCreateWithURL(sheetURL as CFURL, nil),
      let sheet = CGImageSourceCreateImageAtIndex(source, 0, nil) else { fatalError("não li \(sheetURL.path)") }
let width = sheet.width, height = sheet.height
let cellW = width / 3, cellH = height / 2
let alphaInfo = sheet.alphaInfo
let hasAlpha = ![.none, .noneSkipFirst, .noneSkipLast].contains(alphaInfo)

// Máscara de 8 bits do tamanho da prancha (origem em cima, como na imagem).
var mask = [UInt8](repeating: 0, count: width * height)

if hasAlpha {
  // Alfa de verdade: copia o canal alfa (desenhando a prancha num contexto RGBA não pré-multiplicado não dá; o alfa
  // basta, e ele não depende da pré-multiplicação).
  var rgba = [UInt8](repeating: 0, count: width * height * 4)
  let ctx = CGContext(data: &rgba, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
                      space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
  ctx.draw(sheet, in: CGRect(x: 0, y: 0, width: width, height: height))
  for i in 0..<(width * height) { mask[i] = rgba[i * 4 + 3] }
}

var faces: [[String: Double]] = []
for i in 0..<6 {
  let origin = CGPoint(x: (i % 3) * cellW, y: (i / 3) * cellH)
  guard let cell = sheet.cropping(to: CGRect(x: Int(origin.x), y: Int(origin.y), width: cellW, height: cellH)) else {
    fatalError("célula \(i) fora da prancha")
  }
  let handler = VNImageRequestHandler(cgImage: cell)

  let faceRequest = VNDetectFaceRectanglesRequest()
  try handler.perform([faceRequest])
  guard let face = faceRequest.results?.max(by: { $0.boundingBox.width < $1.boundingBox.width })?.boundingBox else {
    fatalError("rosto não encontrado na célula \(i) de \(sheetURL.lastPathComponent)")
  }
  faces.append([
    "cx": Double(face.midX) * Double(cellW),
    "cy": Double(1 - face.midY) * Double(cellH),
    "h": Double(face.height) * Double(cellH),
  ])

  if !hasAlpha {
    let maskRequest = VNGenerateForegroundInstanceMaskRequest()
    try handler.perform([maskRequest])
    guard let obs = maskRequest.results?.first else { fatalError("sem máscara na célula \(i)") }
    let buffer = try obs.generateScaledMaskForImage(forInstances: obs.allInstances, from: handler)
    CVPixelBufferLockBaseAddress(buffer, .readOnly)
    let base = CVPixelBufferGetBaseAddress(buffer)!
    let stride = CVPixelBufferGetBytesPerRow(buffer)
    let bw = CVPixelBufferGetWidth(buffer), bh = CVPixelBufferGetHeight(buffer)
    precondition(bw == cellW && bh == cellH, "máscara \(bw)x\(bh) ≠ célula \(cellW)x\(cellH)")
    for y in 0..<bh {
      let row = (base + y * stride).assumingMemoryBound(to: Float32.self)
      for x in 0..<bw {
        let v = max(0, min(1, row[x]))
        mask[(Int(origin.y) + y) * width + Int(origin.x) + x] = UInt8((v * 255).rounded())
      }
    }
    CVPixelBufferUnlockBaseAddress(buffer, .readOnly)
  }
}

// Gravação da máscara (PNG em tons de cinza) e dos rostos.
let maskURL = outDir.appendingPathComponent("\(persona)-mask.png")
let provider = CGDataProvider(data: Data(mask) as CFData)!
let maskImage = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 8, bytesPerRow: width,
                        space: CGColorSpaceCreateDeviceGray(), bitmapInfo: CGBitmapInfo(rawValue: 0), provider: provider,
                        decode: nil, shouldInterpolate: false, intent: .defaultIntent)!
let dest = CGImageDestinationCreateWithURL(maskURL as CFURL, UTType.png.identifier as CFString, 1, nil)!
CGImageDestinationAddImage(dest, maskImage, nil)
guard CGImageDestinationFinalize(dest) else { fatalError("falhou ao gravar \(maskURL.path)") }

let info: [String: Any] = ["persona": persona, "real_alpha": hasAlpha, "cell": [cellW, cellH], "faces": faces]
let json = try JSONSerialization.data(withJSONObject: info, options: [.prettyPrinted, .sortedKeys])
try json.write(to: outDir.appendingPathComponent("\(persona)-faces.json"))
print("\(persona): máscara \(hasAlpha ? "do canal alfa" : "do Vision (fundo pintado)"), \(faces.count) rostos")

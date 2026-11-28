// Recorta as artes dos personagens (fundo xadrez "falso", desenhado pelo gerador) e padroniza o enquadramento pelo
// rosto, para as poses do busto trocarem sem "pular". Usa só o Vision e o Core Image do macOS (sem instalar nada).
// Uso: swift recortar.swift <entrada.png> <saida.webp|png> <busto|meio-corpo> [lado]
import AppKit
import CoreImage
import ImageIO
import UniformTypeIdentifiers
import Vision

let args = CommandLine.arguments
guard args.count >= 4 else { fatalError("uso: recortar.swift entrada saida busto|meio-corpo [lado]") }
let entrada = URL(fileURLWithPath: args[1])
let saida = URL(fileURLWithPath: args[2])
let modo = args[3]
let lado = args.count > 4 ? Int(args[4])! : 320

guard let fonte = CGImageSourceCreateWithURL(entrada as CFURL, nil),
      let original = CGImageSourceCreateImageAtIndex(fonte, 0, nil) else { fatalError("não li \(entrada.path)") }
let largura = CGFloat(original.width), altura = CGFloat(original.height)
let tratador = VNImageRequestHandler(cgImage: original)

// 1) Rosto (coordenadas do Vision: origem embaixo, normalizadas)
let pedidoRosto = VNDetectFaceRectanglesRequest()
try tratador.perform([pedidoRosto])
guard let rosto = pedidoRosto.results?.max(by: { $0.boundingBox.width < $1.boundingBox.width })?.boundingBox else {
  fatalError("rosto não encontrado em \(entrada.lastPathComponent)")
}
let rostoX = rosto.midX * largura
let rostoY = (1 - rosto.midY) * altura            // origem em cima
let rostoA = rosto.height * altura

// 2) Máscara do personagem (sujeito em primeiro plano)
let pedidoMascara = VNGenerateForegroundInstanceMaskRequest()
try tratador.perform([pedidoMascara])
guard let obs = pedidoMascara.results?.first else { fatalError("sem máscara em \(entrada.lastPathComponent)") }
let buffer = try obs.generateMaskedImage(ofInstances: obs.allInstances, from: tratador, croppedToInstancesExtent: false)
var recorte = CIImage(cvPixelBuffer: buffer)

// 3) Enquadramento padronizado pelo rosto.
//    busto: quadrado; rosto com 45% da altura do quadro, centro do rosto a 42% do topo.
//    meio-corpo: 4:5; rosto com 20% da altura, centro do rosto a 34% do topo (espaço para a mão que acena).
let (fracRosto, centroY, proporcao): (CGFloat, CGFloat, CGFloat) = modo == "busto" ? (0.45, 0.42, 1.0) : (0.20, 0.34, 0.8)
let quadroA = rostoA / fracRosto
let quadroL = quadroA * proporcao
let topo = rostoY - quadroA * centroY
let esquerda = rostoX - quadroL / 2
// Core Image tem origem embaixo
let caixa = CGRect(x: esquerda, y: altura - (topo + quadroA), width: quadroL, height: quadroA)
recorte = recorte.cropped(to: caixa).transformed(by: CGAffineTransform(translationX: -caixa.minX, y: -caixa.minY))
let escala = CGFloat(lado) / quadroL
recorte = recorte.transformed(by: CGAffineTransform(scaleX: escala, y: escala))
let finalL = lado, finalA = Int((CGFloat(lado) / proporcao).rounded())
let contexto = CIContext()
guard let img = contexto.createCGImage(recorte, from: CGRect(x: 0, y: 0, width: finalL, height: finalA)) else { fatalError("render") }

// 4) Gravação (WebP se o sistema suportar, senão PNG)
let tipo: UTType = saida.pathExtension == "webp" ? .webP : .png
guard let destino = CGImageDestinationCreateWithURL(saida as CFURL, tipo.identifier as CFString, 1, nil) else {
  fatalError("sem gravador para \(tipo.identifier)")
}
CGImageDestinationAddImage(destino, img, [kCGImageDestinationLossyCompressionQuality: 0.82] as CFDictionary)
guard CGImageDestinationFinalize(destino) else { fatalError("falhou ao gravar \(saida.path)") }
print("\(saida.lastPathComponent): rosto \(Int(rostoA))px, quadro \(Int(quadroL))x\(Int(quadroA)) → \(finalL)x\(finalA)")

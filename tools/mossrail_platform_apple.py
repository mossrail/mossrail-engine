"""Generate a local Apple source handoff around an existing offline HTML/WASM game."""
import base64
import binascii
import hashlib
import json
import plistlib
import re

from export_game import html_refs,local_ref,path_name

BUNDLE=re.compile(r'[a-z][a-z0-9-]*(?:\.[a-z][a-z0-9-]*){1,7}\Z')
NAME='MossrailApple'
TARGET='00000000000000000000000A'

SWIFT=r'''import Foundation
import SwiftUI
import WebKit
import Metal
#if os(iOS)
import UIKit
#elseif os(macOS)
import AppKit
#endif

@MainActor
final class OfflineGame: NSObject, ObservableObject, WKNavigationDelegate, WKUIDelegate {
    @Published private(set) var failure: String?
    let view: WKWebView
    private let gameRoot: URL?
    // SDK capability only; the bundled game still renders through WKWebView.
    let metalAvailable = MTLCreateSystemDefaultDevice() != nil
    init(entry: String) {
        let config = WKWebViewConfiguration()
        config.defaultWebpagePreferences.allowsContentJavaScript = true
        config.preferences.javaScriptCanOpenWindowsAutomatically = false
        #if os(iOS)
        config.allowsInlineMediaPlayback = true
        #endif
        view = WKWebView(frame: .zero, configuration: config)
        gameRoot = Bundle.main.resourceURL?.appendingPathComponent("Game", isDirectory: true).resolvingSymlinksInPath()
        super.init()
        view.navigationDelegate = self
        view.uiDelegate = self
        view.allowsBackForwardNavigationGestures = false
        #if os(iOS)
        // UIKit delivers touch/pointer events to the existing portable game.
        view.allowsLinkPreview = false
        view.scrollView.bounces = false
        #endif
        guard let folder = gameRoot else { failure = "Recursos locais ausentes."; return }
        let page = entry.split(separator: "/").reduce(folder) { $0.appendingPathComponent(String($1)) }
        guard insideGame(page), FileManager.default.fileExists(atPath: page.path) else {
            failure = "O jogo local não foi encontrado no app."; return
        }
        let rule = #"[{"trigger":{"url-filter":"^(https?|wss?|ftp|ftps)://"},"action":{"type":"block"}}]"#
        WKContentRuleListStore.default().compileContentRuleList(forIdentifier: "MossrailOfflineOnly-v1",
                                                               encodedContentRuleList: rule) { [weak self] rules, _ in
            DispatchQueue.main.async {
                guard let self = self else { return }
                guard let rules = rules else { self.failure = "Não foi possível ativar o modo local."; return }
                self.view.configuration.userContentController.add(rules)
                self.view.loadFileURL(page, allowingReadAccessTo: folder)
            }
        }
    }
    private func insideGame(_ url: URL) -> Bool {
        guard url.isFileURL, let root = gameRoot else { return false }
        let parts = url.resolvingSymlinksInPath().standardizedFileURL.pathComponents
        let base = root.standardizedFileURL.pathComponents
        return parts.count > base.count && parts.prefix(base.count).elementsEqual(base)
    }
    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard action.targetFrame != nil, let url = action.request.url, insideGame(url) else {
            decisionHandler(.cancel); return
        }
        decisionHandler(.allow)
    }
    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration,
                 for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? { nil }
    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                 withError error: Error) { failure = "Falha ao carregar o jogo local." }
}

#if os(iOS)
struct GameView: UIViewRepresentable {
    let game: OfflineGame
    func makeUIView(context: Context) -> WKWebView { game.view }
    func updateUIView(_ view: WKWebView, context: Context) {}
}
#elseif os(macOS)
struct GameView: NSViewRepresentable {
    let game: OfflineGame
    func makeNSView(context: Context) -> WKWebView { game.view }
    func updateNSView(_ view: WKWebView, context: Context) {}
}
#endif

@main @MainActor
struct MossrailApple: App {
    @StateObject private var game = OfflineGame(entry: @ENTRY@)
    var body: some Scene {
        WindowGroup {
            ZStack {
                GameView(game: game)
                    .accessibilityLabel("Jogo Mossrail")
                if let failure = game.failure {
                    Text(failure).padding()
                }
            }
            .accessibilityValue(game.metalAvailable ? "Metal disponível; jogo WebKit" : "Jogo WebKit")
        }
    }
}
'''

PBX=r'''// !$*UTF8*$!
{
 archiveVersion = 1;
 classes = {};
 objectVersion = 56;
 objects = {
  000000000000000000000001 = {isa = PBXFileReference; lastKnownFileType = sourcecode.swift; path = MossrailApple.swift; sourceTree = "<group>"; };
  000000000000000000000002 = {isa = PBXFileReference; lastKnownFileType = text.plist.xml; path = Info.plist; sourceTree = "<group>"; };
  000000000000000000000003 = {isa = PBXFileReference; lastKnownFileType = folder; path = Game; sourceTree = "<group>"; };
  000000000000000000000004 = {isa = PBXFileReference; explicitFileType = wrapper.application; path = MossrailApple.app; sourceTree = BUILT_PRODUCTS_DIR; };
  000000000000000000000005 = {isa = PBXBuildFile; fileRef = 000000000000000000000001; };
  000000000000000000000006 = {isa = PBXBuildFile; fileRef = 000000000000000000000003; };
  000000000000000000000007 = {isa = PBXSourcesBuildPhase; buildActionMask = 2147483647; files = (000000000000000000000005,); runOnlyForDeploymentPostprocessing = 0; };
  000000000000000000000008 = {isa = PBXResourcesBuildPhase; buildActionMask = 2147483647; files = (000000000000000000000006,); runOnlyForDeploymentPostprocessing = 0; };
  000000000000000000000009 = {isa = PBXFrameworksBuildPhase; buildActionMask = 2147483647; files = (); runOnlyForDeploymentPostprocessing = 0; };
  00000000000000000000000A = {isa = PBXNativeTarget; buildConfigurationList = 000000000000000000000012;
    buildPhases = (000000000000000000000007,000000000000000000000009,000000000000000000000008,);
    buildRules = (); dependencies = (); name = MossrailApple; productName = MossrailApple;
    productReference = 000000000000000000000004; productType = "com.apple.product-type.application"; };
  00000000000000000000000B = {isa = PBXGroup; children = (00000000000000000000000C,000000000000000000000003,00000000000000000000000D,); sourceTree = "<group>"; };
  00000000000000000000000C = {isa = PBXGroup; path = Sources; children = (000000000000000000000001,000000000000000000000002,); sourceTree = "<group>"; };
  00000000000000000000000D = {isa = PBXGroup; name = Products; children = (000000000000000000000004,); sourceTree = "<group>"; };
  00000000000000000000000E = {isa = PBXProject; attributes = {LastSwiftUpdateCheck = 1600; LastUpgradeCheck = 1600; };
     buildConfigurationList = 000000000000000000000013; compatibilityVersion = "Xcode 14.0";
     developmentRegion = en; knownRegions = (en,Base,); hasScannedForEncodings = 0;
     mainGroup = 00000000000000000000000B; productRefGroup = 00000000000000000000000D;
     projectDirPath = ""; projectRoot = ""; targets = (00000000000000000000000A,); };
  00000000000000000000000F = {isa = XCBuildConfiguration; name = Debug; buildSettings = {@SETTINGS@ SWIFT_OPTIMIZATION_LEVEL = "-Onone"; }; };
  000000000000000000000010 = {isa = XCBuildConfiguration; name = Release; buildSettings = {@SETTINGS@ SWIFT_OPTIMIZATION_LEVEL = "-O"; }; };
  000000000000000000000011 = {isa = XCBuildConfiguration; name = Debug; buildSettings = {}; };
  000000000000000000000014 = {isa = XCBuildConfiguration; name = Release; buildSettings = {}; };
  000000000000000000000012 = {isa = XCConfigurationList; buildConfigurations = (00000000000000000000000F,000000000000000000000010,); defaultConfigurationIsVisible = 0; defaultConfigurationName = Release; };
  000000000000000000000013 = {isa = XCConfigurationList; buildConfigurations = (000000000000000000000011,000000000000000000000014,); defaultConfigurationIsVisible = 0; defaultConfigurationName = Release; };
 };
 rootObject = 00000000000000000000000E;
}
'''

REF=f'<BuildableReference BuildableIdentifier="primary" BlueprintIdentifier="{TARGET}" BuildableName="{NAME}.app" BlueprintName="{NAME}" ReferencedContainer="container:{NAME}.xcodeproj" />'
SCHEME=f'''<?xml version="1.0" encoding="UTF-8"?>
<Scheme LastUpgradeVersion="1600" version="1.7">
  <BuildAction parallelizeBuildables="YES" buildImplicitDependencies="YES"><BuildActionEntries>
    <BuildActionEntry buildForTesting="YES" buildForRunning="YES" buildForProfiling="YES" buildForArchiving="YES" buildForAnalyzing="YES">{REF}</BuildActionEntry>
  </BuildActionEntries></BuildAction>
  <TestAction buildConfiguration="Debug" selectedDebuggerIdentifier="Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier="Xcode.DebuggerFoundation.Launcher.LLDB" shouldUseLaunchSchemeArgsEnv="YES"><Testables /></TestAction>
  <LaunchAction buildConfiguration="Debug" selectedDebuggerIdentifier="Xcode.DebuggerFoundation.Debugger.LLDB" selectedLauncherIdentifier="Xcode.DebuggerFoundation.Launcher.LLDB" launchStyle="0" useCustomWorkingDirectory="NO" ignoresPersistentStateOnLaunch="NO" debugDocumentVersioning="YES" debugServiceExtension="internal" allowLocationSimulation="YES"><BuildableProductRunnable runnableDebuggingMode="0">{REF}</BuildableProductRunnable></LaunchAction>
  <ProfileAction buildConfiguration="Release" shouldUseLaunchSchemeArgsEnv="YES"><BuildableProductRunnable runnableDebuggingMode="0">{REF}</BuildableProductRunnable></ProfileAction>
  <AnalyzeAction buildConfiguration="Debug" />
  <ArchiveAction buildConfiguration="Release" revealArchiveInOrganizer="YES" />
</Scheme>
'''

README=r'''# Mossrail: handoff para Apple

Abra MossrailApple.xcodeproj no Xcode com SDKs macOS e iOS. O ponto de
entrada de Game/ vem do export portátil existente, com WebAssembly
embutido no HTML. O app usa SwiftUI e WKWebView, não um backend de
renderização Metal. Ele consulta disponibilidade de Metal pelo SDK.
Toques continuam no WebKit para os controles do player; valide o fluxo
físico e a compatibilidade do WASM, áudio, teclado, orientação e dados
locais no dispositivo antes de distribuir. Não há arte, ícone ou
assinatura de distribuição adicionada pelo handoff.

Em Apple Silicon, para verificar uma build local sem distribuí-la:

```sh
xcodebuild -project MossrailApple.xcodeproj -scheme MossrailApple \
  -sdk macosx -destination 'generic/platform=macOS' ARCHS=arm64 build
xcodebuild -project MossrailApple.xcodeproj -scheme MossrailApple \
  -sdk iphonesimulator -destination 'generic/platform=iOS Simulator' \
  CODE_SIGNING_ALLOWED=NO ARCHS=arm64 build
```

A opção sem assinatura acima é apenas para o simulador. Para iPhone ou
iPad real, configure o identificador, Team, certificado e provisionamento
oficiais em Signing & Capabilities. Escolha o dispositivo conectado ou
dispositivo iOS genérico para Archive. Para distribuição Apple, forneça
ícones, valide o Archive no Xcode e use Organizer e os perfis da equipe.
Para macOS fora da loja, siga Developer ID, Hardened Runtime, notarização
e staple oficiais antes de distribuir. Nada aqui fornece chaves
ou contorna validações. O pacote de fontes não é .app, .ipa ou .xcarchive.

O destino tem acesso ao diretório Game do bundle e bloqueia navegações
externas. A regra de conteúdo WebKit é instalada antes do carregamento.
Use o player portátil autocontido do Mossrail; não dependa de modelos,
URLs de serviço, arquivos de disco externos ou fetch de WASM separado
com origem file://. Para validar localmente, abra o jogo em modo avião.
'''


def embedded_wasm(data):
    match=re.search(rb'<script\b[^>]{0,256}\bid=["\']oficina-wasm["\'][^>]{0,256}>\s*([A-Za-z0-9+/=]+)\s*</script>',
                    data,re.IGNORECASE)
    if match is None:
        return None
    try:
        raw=base64.b64decode(match[1],validate=True)
    except binascii.Error as exc:
        raise ValueError('Invalid embedded Mossrail WASM module.') from exc
    if not raw.startswith(b'\x00asm\x01\x00\x00\x00'):
        raise ValueError('Embedded Mossrail content lacks a WebAssembly v1 header.')
    return {'bytes':len(raw),'sha256':hashlib.sha256(raw).hexdigest()}


def scaffold(title,entry,files,appid='online.mossrail.game'):
    if (type(title) is not str or not title.strip() or len(title)>80 or not title.isprintable()
            or type(appid) is not str or len(appid)>128 or not BUNDLE.fullmatch(appid)
            or type(files) is not dict or not 1<=len(files)<=1024):
        raise ValueError('Invalid Apple handoff metadata.')
    entry=path_name(entry)
    if entry not in files or not entry.lower().endswith('.html'):
        raise ValueError('Expected a declared local HTML entry.')
    total=0
    names=set()
    for key,data in files.items():
        path_name(key)
        fold=key.casefold()
        if fold in names or type(data) is not bytes:
            raise ValueError('Duplicate case-folded Apple path or non-byte content.')
        names.add(fold)
        total+=len(data)
        if total>64*1024*1024:
            raise ValueError('Apple handoff resources exceed 64 MiB.')
    if any(any('/'.join(key.split('/')[:i]) in names for i in range(1,len(key.split('/')))) for key in names):
        raise ValueError('Apple bundle file/directory collision.')
    for key,data in files.items():
        if key.lower().endswith('.html'):
            for reference in html_refs(data):
                path=local_ref(reference,key)
                if path is not None and path not in files:
                    raise ValueError('Apple handoff HTML has an undeclared resource.')
    orientation=['UIInterfaceOrientationPortrait','UIInterfaceOrientationLandscapeLeft','UIInterfaceOrientationLandscapeRight']
    info={'CFBundleDevelopmentRegion':'$(DEVELOPMENT_LANGUAGE)','CFBundleDisplayName':title,
          'CFBundleExecutable':'$(EXECUTABLE_NAME)','CFBundleIdentifier':'$(PRODUCT_BUNDLE_IDENTIFIER)',
          'CFBundleInfoDictionaryVersion':'6.0','CFBundleName':'$(PRODUCT_NAME)','CFBundlePackageType':'APPL',
          'CFBundleShortVersionString':'1.0','CFBundleVersion':'1','UILaunchScreen':{},
          'UISupportedInterfaceOrientations':orientation,'UISupportedInterfaceOrientations~ipad':
              ['UIInterfaceOrientationPortraitUpsideDown',*orientation]}
    settings={'CODE_SIGN_STYLE':'Automatic','GENERATE_INFOPLIST_FILE':'NO','INFOPLIST_FILE':'Sources/Info.plist',
              'PRODUCT_BUNDLE_IDENTIFIER':appid,'PRODUCT_NAME':'MossrailApple','SWIFT_VERSION':'5.0',
              'SDKROOT':'macosx','SUPPORTED_PLATFORMS':'macosx iphoneos iphonesimulator',
              'MACOSX_DEPLOYMENT_TARGET':'13.0','IPHONEOS_DEPLOYMENT_TARGET':'16.0',
              'SUPPORTS_MACCATALYST':'NO','TARGETED_DEVICE_FAMILY':'1,2',
              'INFOPLIST_KEY_UIApplicationSceneManifest_Generation':'YES'}
    pairs=' '.join(f'{key} = {json.dumps(value,ensure_ascii=True)};' for key,value in sorted(settings.items()))
    content={f'{NAME}.xcodeproj/project.pbxproj':PBX.replace('@SETTINGS@',pairs).encode(),
             f'{NAME}.xcodeproj/xcshareddata/xcschemes/{NAME}.xcscheme':SCHEME.encode(),
             'Sources/MossrailApple.swift':SWIFT.replace('@ENTRY@',json.dumps(entry)).encode(),
             'Sources/Info.plist':plistlib.dumps(info),'README-APPLE.md':README.encode()}
    content.update({'Game/'+key:value for key,value in files.items()})
    receipt={'schema':'mossrail.apple-source/v1','bundle_identifier':appid,'entry':'Game/'+entry,
             'targets':['macos-arm64','ios-arm64','ipados-arm64','ios-simulator-arm64'],
             'hardware_verified':False,'xcode_build_verified':False,'signed':False,
             'embedded_wasm':embedded_wasm(files[entry]),
             'renderer':'WKWebView portable HTML/WASM (Metal capability probe only)',
             'files':{k:{'bytes':len(v),'sha256':hashlib.sha256(v).hexdigest()} for k,v in sorted(content.items())}}
    content['apple-handoff.json']=(json.dumps(receipt,sort_keys=True,ensure_ascii=True)+'\n').encode()
    return content

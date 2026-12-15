#!/usr/bin/env bash
# Gera o APK Android do comparador (WebView em tela cheia do programa).
# Requer JDK 17+ e Android SDK (platforms;android-34, build-tools;34.0.0)
# em $ANDROID_SDK_ROOT ou /tmp/android-sdk.
# Para na primeira falha, sem gerar APK quebrado.
set -euo pipefail
: "${SENHA_KEYSTORE:?Defina SENHA_KEYSTORE com a senha da chave de assinatura (guardada fora do repositório)}"
cd "$(dirname "$0")"
# Localiza o kit do Android instalado na máquina.
SDK="${ANDROID_SDK_ROOT:-/tmp/android-sdk}"
BT="$SDK/build-tools/34.0.0"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"
SAIDA="${1:-comparador-de-melhores-precos.apk}"
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT

# Compila os recursos (ícone, nome) e monta a base do APK.
"$BT/aapt2" compile --dir app/src/main/res -o "$BUILD/res.zip"
"$BT/aapt2" link -o "$BUILD/base.apk" -I "$ANDROID_JAR" \
  --manifest app/src/main/AndroidManifest.xml "$BUILD/res.zip" \
  --min-sdk-version 24 --target-sdk-version 34 \
  --version-code 2 --version-name 1.1
# Compila o código Java do aplicativo.
mkdir -p "$BUILD/classes"
javac -source 17 -target 17 -cp "$ANDROID_JAR" -d "$BUILD/classes" \
  app/src/main/java/br/com/adenyson/comparador/MainActivity.java
# Converte o código compilado para o formato que o Android executa.
"$BT/d8" --lib "$ANDROID_JAR" --min-api 24 --output "$BUILD" \
  "$BUILD"/classes/br/com/adenyson/comparador/*.class
# Junta o código dentro do APK.
cp "$BUILD/base.apk" "$BUILD/com-dex.apk"
cd "$BUILD" && zip -q com-dex.apk classes.dex && cd - >/dev/null
# Alinha o arquivo para o Android instalar sem reclamar.
"$BT/zipalign" -f 4 "$BUILD/com-dex.apk" "$BUILD/alinhado.apk"
# Cria a chave de assinatura uma única vez; a senha vem do ambiente.
if [ ! -f comparador.keystore ]; then
  keytool -genkeypair -keystore comparador.keystore -alias comparador \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass "$SENHA_KEYSTORE" -keypass "$SENHA_KEYSTORE" \
    -dname "CN=Adenyson, O=Comparador de melhores precos, C=BR" >/dev/null 2>&1
fi
# Assina o APK para poder instalar no celular da família.
"$BT/apksigner" sign --ks comparador.keystore --ks-pass "pass:$SENHA_KEYSTORE" \
  --key-pass "pass:$SENHA_KEYSTORE" --out "$SAIDA" "$BUILD/alinhado.apk"
"$BT/apksigner" verify "$SAIDA"
# Mostra o arquivo final gerado e o tamanho dele.
ls -la "$SAIDA"

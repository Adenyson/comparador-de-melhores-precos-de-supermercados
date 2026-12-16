#!/usr/bin/env bash
# Gera o APK Android do comparador (WebView em tela cheia do programa).
# Requer JDK 17+ e Android SDK (platforms;android-34, build-tools;34.0.0)
# em $ANDROID_SDK_ROOT ou /tmp/android-sdk.
set -euo pipefail
: "${SENHA_KEYSTORE:?Defina SENHA_KEYSTORE com a senha da chave de assinatura (guardada fora do repositório)}"
cd "$(dirname "$0")"
SDK="${ANDROID_SDK_ROOT:-/tmp/android-sdk}"
BT="$SDK/build-tools/34.0.0"
ANDROID_JAR="$SDK/platforms/android-34/android.jar"
SAIDA="${1:-comparador-de-melhores-precos.apk}"
# Versão automática: fase (versao-fase.txt) . total de commits (versao.py)
COMMITS="$(python3 ../versao.py --commits)"
VERSAO="$(python3 ../versao.py | python3 -c 'import json,sys; print(json.load(sys.stdin)["versao"])')"
echo "Gerando APK versão $VERSAO (versionCode $COMMITS)"
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT

"$BT/aapt2" compile --dir app/src/main/res -o "$BUILD/res.zip"
"$BT/aapt2" link -o "$BUILD/base.apk" -I "$ANDROID_JAR" \
  --manifest app/src/main/AndroidManifest.xml "$BUILD/res.zip" \
  --min-sdk-version 24 --target-sdk-version 34 \
  --version-code "$COMMITS" --version-name "$VERSAO"
mkdir -p "$BUILD/classes"
javac -source 17 -target 17 -cp "$ANDROID_JAR" -d "$BUILD/classes" \
  app/src/main/java/br/com/adenyson/comparador/MainActivity.java
"$BT/d8" --lib "$ANDROID_JAR" --min-api 24 --output "$BUILD" \
  "$BUILD"/classes/br/com/adenyson/comparador/*.class
cp "$BUILD/base.apk" "$BUILD/com-dex.apk"
cd "$BUILD" && zip -q com-dex.apk classes.dex && cd - >/dev/null
zipalign -f 4 "$BUILD/com-dex.apk" "$BUILD/alinhado.apk"
if [ ! -f comparador.keystore ]; then
  keytool -genkeypair -keystore comparador.keystore -alias comparador \
    -keyalg RSA -keysize 2048 -validity 10000 \
    -storepass "$SENHA_KEYSTORE" -keypass "$SENHA_KEYSTORE" \
    -dname "CN=Adenyson, O=Comparador de melhores precos, C=BR" >/dev/null 2>&1
fi
"$BT/apksigner" sign --ks comparador.keystore --ks-pass "pass:$SENHA_KEYSTORE" \
  --key-pass "pass:$SENHA_KEYSTORE" --out "$SAIDA" "$BUILD/alinhado.apk"
"$BT/apksigner" verify "$SAIDA"
ls -la "$SAIDA"

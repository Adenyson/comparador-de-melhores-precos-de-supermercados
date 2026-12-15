package br.com.adenyson.comparador;

import android.app.Activity;
import android.os.Bundle;
import android.view.Gravity;
import android.webkit.CookieManager;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.LinearLayout;
import android.widget.TextView;

/**
 * Aplicativo do Comparador de melhores preços de supermercados.
 * Abre o programa do servidor em tela cheia, mantendo o login da família.
 *
 * App criado por Adenyson. Para mais contatos, envie um e-mail para
 * adenyson@outlook.com
 */
public class MainActivity extends Activity {
    private WebView webView;

    // Ao abrir o aplicativo: monta a tela com o programa do servidor
    // em tela cheia e o rodapé com o nome do Adenyson embaixo.
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout raiz = new LinearLayout(this);
        raiz.setOrientation(LinearLayout.VERTICAL);

        webView = new WebView(this);
        // Liga o que a página precisa para funcionar igual ao navegador:
        // JavaScript, memória local da página e zoom ajustado à tela.
        WebSettings config = webView.getSettings();
        config.setJavaScriptEnabled(true);
        config.setDomStorageEnabled(true);
        config.setLoadWithOverviewMode(true);
        config.setUseWideViewPort(true);
        // Aceita cookies para o login da família continuar valendo
        // quando fechar e abrir o aplicativo de novo.
        CookieManager.getInstance().setAcceptCookie(true);
        CookieManager.getInstance().setAcceptThirdPartyCookies(webView, true);
        webView.setWebViewClient(new WebViewClient());
        webView.setWebChromeClient(new WebChromeClient());
        // Endereço público do programa no servidor do Adenyson.
        webView.loadUrl("https://servidor.tail99836a.ts.net/");
        raiz.addView(webView, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));

        // Rodapé fixo do aplicativo, sempre visível embaixo da tela.
        TextView rodape = new TextView(this);
        rodape.setText("App criado por Adenyson. Para mais contatos, "
                + "envie um e-mail para adenyson@outlook.com");
        rodape.setGravity(Gravity.CENTER);
        rodape.setTextSize(12);
        rodape.setPadding(16, 10, 16, 14);
        raiz.addView(rodape, new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                LinearLayout.LayoutParams.WRAP_CONTENT));

        setContentView(raiz);
    }

    // Botão voltar do celular: volta na página antes de fechar o app.
    @Override
    public void onBackPressed() {
        if (webView != null && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }
}

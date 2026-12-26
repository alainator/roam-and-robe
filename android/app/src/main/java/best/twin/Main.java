package best.twin;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ContentValues;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Insets;
import android.net.Uri;
import android.os.Bundle;
import android.provider.MediaStore;
import android.text.InputType;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.EditText;
import android.widget.FrameLayout;

import androidx.webkit.WebSettingsCompat;
import androidx.webkit.WebViewFeature;

import java.util.Locale;

/** The window: your own Roam or Robe, with its sign-in, photos, tickets, and the bridge ("Phone" in the page) to what only an app can do. */
public class Main extends Activity {
    static final int FILE = 1;
    WebView web;
    Uri home, shot;
    ValueCallback<Uri[]> wants;
    Extra extra;
    android.speech.tts.TextToSpeech voice;

    static SharedPreferences keep(android.content.Context c) { return c.getSharedPreferences("app", MODE_PRIVATE); }

    static String address(android.content.Context c) { return keep(c).getString("url", BuildConfig.URL); }

    @SuppressLint("SetJavaScriptEnabled")
    @Override public void onCreate(Bundle b) {
        super.onCreate(b);
        web = new WebView(this);
        web.setBackgroundColor(0xFF131210);
        FrameLayout box = new FrameLayout(this);
        box.addView(web);
        box.setBackgroundColor(0xFF131210);
        box.setOnApplyWindowInsetsListener((v, w) -> {      // under the status bar and over the keyboard
            Insets i = android.os.Build.VERSION.SDK_INT >= 30 ? w.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime()) : w.getSystemWindowInsets();
            v.setPadding(i.left, i.top, i.right, i.bottom);
            return android.os.Build.VERSION.SDK_INT >= 30 ? WindowInsets.CONSUMED : w.consumeSystemWindowInsets();      // (else the web view makes room for the same bars once more)
        });
        setContentView(box);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setUserAgentString(s.getUserAgentString().replace("; wv", "") + " " + getString(R.string.app_name) + "App/" + BuildConfig.VERSION_NAME);
        CookieManager.getInstance().setAcceptCookie(true);
        if (WebViewFeature.isFeatureSupported(WebViewFeature.WEB_AUTHENTICATION)) WebSettingsCompat.setWebAuthenticationSupport(s, WebSettingsCompat.WEB_AUTHENTICATION_SUPPORT_FOR_APP);
        web.addJavascriptInterface(new Bridge(), "Phone");
        web.setWebViewClient(new Client());
        web.setWebChromeClient(new Chrome());
        web.setDownloadListener((url, ua, disposition, mime, length) -> open(Uri.parse(url), mime));
        extra = new Extra(this);
        if (address(this).isEmpty()) ask(""); else { home = Uri.parse(address(this)); if (b == null || web.restoreState(b) == null) go(getIntent()); }
    }

    /** Where their server is: asked once, and again from the page that says it didn’t answer. */
    void ask(String was) {
        EditText e = new EditText(this);
        e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        e.setHint("https://" + getString(R.string.app_name).toLowerCase(Locale.ROOT) + ".example.com");
        e.setText(was);
        FrameLayout f = new FrameLayout(this);
        int gap = Math.round(20 * getResources().getDisplayMetrics().density);
        f.setPadding(gap, 0, gap, 0);
        f.addView(e);
        new AlertDialog.Builder(this).setTitle("Where is your " + getString(R.string.app_name) + "?").setView(f).setCancelable(home != null).setPositiveButton("Open", (d, w) -> {
            String u = e.getText().toString().trim();
            if (!u.contains("://")) u = (u.matches("(?i)([\\d.]+|[^./:]+|[^/:]+\\.(local|lan|internal))([:/].*)?") ? "http://" : "https://") + u;      // (one at home, by its number or a short name, seldom has https)
            if (Uri.parse(u).getHost() == null || Uri.parse(u).getHost().isEmpty()) { ask(u); return; }
            keep(this).edit().putString("url", u).apply();
            home = Uri.parse(u);
            go(null);
        }).show();
    }

    void go(Intent i) {
        String at = home.toString().replaceAll("/+$", "") + "/";
        if (i != null && Intent.ACTION_SEND.equals(i.getAction())) at += "?title=" + Uri.encode(String.valueOf(i.getStringExtra(Intent.EXTRA_SUBJECT))) + "&text=" + Uri.encode(String.valueOf(i.getStringExtra(Intent.EXTRA_TEXT)));
        else if (i != null && i.getStringExtra("at") != null) at += i.getStringExtra("at");
        web.loadUrl(at);
    }

    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); if (home != null && (Intent.ACTION_SEND.equals(i.getAction()) || i.hasExtra("at"))) go(i); }

    boolean ours(String url) { return url != null && home != null && home.getHost() != null && home.getHost().equals(Uri.parse(url).getHost()); }

    /** Outside: the browser, maps, mail. A file of ours is fetched with the sign-in and shown by whatever can show it. */
    void open(Uri u, String mime) {
        if (ours(u.toString()) && mime != null) { Files.show(this, u.toString(), mime); return; }
        try { startActivity(new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE)); } catch (ActivityNotFoundException e) { say("Nothing on this phone opens that."); }
    }

    void say(String t) { runOnUiThread(() -> android.widget.Toast.makeText(this, t, android.widget.Toast.LENGTH_LONG).show()); }

    void js(String code) { runOnUiThread(() -> web.evaluateJavascript(code, null)); }

    class Client extends WebViewClient {
        @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) {
            Uri u = r.getUrl();
            String s = String.valueOf(u.getScheme());
            if (s.equals("twin-address")) { if (r.hasGesture()) ask(home.toString()); return true; }
            if (!s.equals("http") && !s.equals("https")) { open(u, null); return true; }
            if (ours(u.toString()) || !r.isForMainFrame() || r.isRedirect() || !ours(v.getUrl())) return false;      // (the way through the sign-in stays inside)
            if (!r.hasGesture()) return false;
            open(u, null);
            return true;
        }

        @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) {
            if (r.isForMainFrame()) v.loadDataWithBaseURL(null, "<meta name=viewport content='width=device-width'><body style='background:#131210;color:#eee;font:17px sans-serif;padding:32px 22px'><h2>No connection to your server</h2><p>If it only answers at home, turn on your VPN.</p><p><a style='color:#9cf' href='" + home + "'>Try again</a></p><p><a style='color:#9cf' href='twin-address:'>Change the address</a></p>", "text/html", "utf-8", null);
        }

        @Override public void onPageFinished(WebView v, String url) { CookieManager.getInstance().flush(); if (ours(url)) extra.ready(); }
    }

    class Chrome extends WebChromeClient {
        @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
            if (wants != null) wants.onReceiveValue(null);
            wants = cb;
            shot = null;
            try {
                if (p.isCaptureEnabled()) {
                    ContentValues c = new ContentValues();
                    c.put(MediaStore.Images.Media.MIME_TYPE, "image/jpeg");
                    shot = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, c);
                    startActivityForResult(new Intent(MediaStore.ACTION_IMAGE_CAPTURE).putExtra(MediaStore.EXTRA_OUTPUT, shot).addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION), FILE);
                } else {
                    Intent i = p.createIntent().addCategory(Intent.CATEGORY_OPENABLE);
                    if (p.getAcceptTypes().length > 1) i.setType("*/*").putExtra(Intent.EXTRA_MIME_TYPES, p.getAcceptTypes());
                    startActivityForResult(i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE), FILE);
                }
            } catch (ActivityNotFoundException e) { wants = null; return false; }
            return true;
        }
    }

    @Override protected void onActivityResult(int code, int result, Intent d) {
        if (code != FILE || wants == null) { super.onActivityResult(code, result, d); return; }
        Uri[] l = null;
        if (result == RESULT_OK) {
            if (shot != null) l = new Uri[]{shot};
            else if (d != null && d.getClipData() != null) { l = new Uri[d.getClipData().getItemCount()]; for (int i = 0; i < l.length; i++) l[i] = d.getClipData().getItemAt(i).getUri(); }
            else if (d != null && d.getData() != null) l = new Uri[]{d.getData()};
        } else if (shot != null) getContentResolver().delete(shot, null, null);
        wants.onReceiveValue(l);
        wants = null;
    }

    /** What the page may ask for. Only pages of ours: the sign-in page of somebody else gets nothing. */
    class Bridge {
        boolean may() {
            boolean[] yes = {false};
            java.util.concurrent.CountDownLatch l = new java.util.concurrent.CountDownLatch(1);
            runOnUiThread(() -> { yes[0] = ours(web.getUrl()); l.countDown(); });
            try { l.await(2, java.util.concurrent.TimeUnit.SECONDS); } catch (InterruptedException e) { return false; }
            return yes[0];
        }

        @JavascriptInterface public String app() { return BuildConfig.VERSION_NAME; }

        @JavascriptInterface public void awake(boolean on) { if (may()) runOnUiThread(() -> { if (on) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); }); }

        @JavascriptInterface public void speak(String t) {
            if (!may()) return;
            runOnUiThread(() -> {
                if (voice != null) { voice.speak(t, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "x"); return; }
                voice = new android.speech.tts.TextToSpeech(Main.this, ok -> { voice.setLanguage(Locale.US); voice.speak(t, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, "x"); });
            });
        }

        /** What only this one of the twins can do: the timeline (Roam), the tape (Robe). Answers come back through window.phoneSays(…). */
        @JavascriptInterface public String ask(String what, String with) { return may() ? extra.ask(what, with == null ? "" : with) : ""; }
    }

    @Override public void onRequestPermissionsResult(int code, String[] p, int[] r) { extra.permitted(code); }

    @Override protected void onResume() { super.onResume(); web.onResume(); if (extra != null) extra.shown(); }

    @Override protected void onPause() { super.onPause(); CookieManager.getInstance().flush(); }

    @Override protected void onSaveInstanceState(Bundle b) { super.onSaveInstanceState(b); web.saveState(b); }

    @Override protected void onDestroy() { extra.gone(); if (voice != null) voice.shutdown(); web.destroy(); super.onDestroy(); }

    @Override public void onBackPressed() { if (web.canGoBack()) web.goBack(); else super.onBackPressed(); }
}

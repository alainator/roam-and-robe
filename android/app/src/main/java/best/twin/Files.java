package best.twin;

import android.content.ContentValues;
import android.content.Intent;
import android.net.Uri;
import android.provider.MediaStore;
import android.webkit.CookieManager;

import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/** A ticket or picture of the app: into the phone's Downloads, then opened. */
class Files {
    static void show(Main m, String url, String mime) {
        String cookie = CookieManager.getInstance().getCookie(url);
        new Thread(() -> {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL(url).openConnection();
                if (cookie != null) c.setRequestProperty("Cookie", cookie);
                c.setInstanceFollowRedirects(false);
                if (c.getResponseCode() != 200) throw new java.io.IOException("answer " + c.getResponseCode());
                ContentValues v = new ContentValues();
                v.put(MediaStore.Downloads.DISPLAY_NAME, Uri.parse(url).getLastPathSegment());
                v.put(MediaStore.Downloads.MIME_TYPE, mime);
                Uri to = m.getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, v);
                try (InputStream in = c.getInputStream(); OutputStream out = m.getContentResolver().openOutputStream(to)) { in.transferTo(out); }
                m.runOnUiThread(() -> { try { m.startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(to, mime).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)); } catch (android.content.ActivityNotFoundException e) { m.say("Saved in Downloads."); } });
            } catch (Exception e) { m.say("That file didn’t come through."); }
        }).start();
    }
}

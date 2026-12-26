package best.twin;

import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.database.sqlite.SQLiteOpenHelper;
import android.location.Location;
import android.webkit.CookieManager;

import org.json.JSONArray;
import org.json.JSONObject;

import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Where the phone was, kept here until your server has it. Nothing goes anywhere else. */
class Points extends SQLiteOpenHelper {
    private static Points one;
    private static final ExecutorService LINE = Executors.newSingleThreadExecutor();
    static volatile String trouble = "";

    static synchronized Points of(Context c) { if (one == null) one = new Points(c.getApplicationContext()); return one; }

    private final Context ctx;

    private Points(Context c) { super(c, "points", null, 1); ctx = c; }

    @Override public void onCreate(SQLiteDatabase d) { d.execSQL("CREATE TABLE p (t INTEGER PRIMARY KEY, la REAL, lo REAL, acc INTEGER, still INTEGER, tz TEXT)"); }

    @Override public void onUpgrade(SQLiteDatabase d, int a, int b) { }

    void add(Location l, boolean still) {
        ContentValues v = new ContentValues();
        v.put("t", l.getTime() / 1000);
        v.put("la", Math.round(l.getLatitude() * 1e6) / 1e6);
        v.put("lo", Math.round(l.getLongitude() * 1e6) / 1e6);
        v.put("acc", Math.round(l.getAccuracy()));
        v.put("still", still ? 1 : 0);
        v.put("tz", java.util.TimeZone.getDefault().getID());
        getWritableDatabase().insertWithOnConflict("p", null, v, SQLiteDatabase.CONFLICT_REPLACE);
    }

    int waiting() { try (Cursor c = getReadableDatabase().rawQuery("SELECT count(*) FROM p", null)) { c.moveToFirst(); return c.getInt(0); } }

    void forget() { getWritableDatabase().delete("p", null, null); }

    /** Hands them over with the sign-in of the app's window. Without a connection, or signed out, they wait. */
    void send() {
        LINE.execute(() -> {
            try {
                for (int round = 0; round < 40; round++) {
                    JSONArray l = new JSONArray();
                    long last = 0;
                    try (Cursor c = getReadableDatabase().rawQuery("SELECT t, la, lo, acc, still, tz FROM p ORDER BY t LIMIT 500", null)) {
                        while (c.moveToNext()) { last = c.getLong(0); l.put(new JSONArray().put(last).put(c.getDouble(1)).put(c.getDouble(2)).put(c.getInt(3)).put(c.getInt(4)).put(c.getString(5))); }
                    }
                    if (l.length() == 0) { trouble = ""; return; }
                    String url = Main.address(ctx).replaceAll("/+$", "") + "/api/timeline", cookie = CookieManager.getInstance().getCookie(url);
                    HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
                    h.setConnectTimeout(8000);
                    h.setReadTimeout(20000);
                    h.setInstanceFollowRedirects(false);
                    h.setRequestMethod("POST");
                    h.setDoOutput(true);
                    h.setRequestProperty("Content-Type", "application/json");
                    h.setRequestProperty("X-Page", "2");
                    if (cookie != null) h.setRequestProperty("Cookie", cookie);
                    h.getOutputStream().write(new JSONObject().put("points", l).toString().getBytes(StandardCharsets.UTF_8));
                    int code = h.getResponseCode();
                    h.disconnect();
                    if (code != 200) { trouble = code == 302 || code == 401 || code == 403 ? "signed-out" : "error-" + code; return; }
                    getWritableDatabase().delete("p", "t<=?", new String[]{"" + last});
                    Main.keep(ctx).edit().putLong("sent", System.currentTimeMillis()).apply();
                }
            } catch (Exception e) { trouble = "no-connection"; }
        });
    }
}

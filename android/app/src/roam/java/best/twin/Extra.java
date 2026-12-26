package best.twin;

import android.Manifest;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.PowerManager;
import android.provider.Settings;

import org.json.JSONException;
import org.json.JSONObject;

/** Roam's own: the timeline. The page asks "timeline", "timeline-on", "timeline-off", "timeline-send", "timeline-always", "timeline-battery". */
class Extra {
    final Main m;

    Extra(Main m) { this.m = m; }

    String now() {
        try {
            return new JSONObject().put("on", Main.keep(m).getBoolean("track", false)).put("state", Track.state).put("may", Track.may(m)).put("always", has(Manifest.permission.ACCESS_BACKGROUND_LOCATION))
                .put("battery", m.getSystemService(PowerManager.class).isIgnoringBatteryOptimizations(m.getPackageName())).put("waiting", Points.of(m).waiting()).put("sent", Main.keep(m).getLong("sent", 0)).put("trouble", Points.trouble).toString();
        } catch (JSONException e) { return "{}"; }
    }

    boolean has(String p) { return m.checkSelfPermission(p) == android.content.pm.PackageManager.PERMISSION_GRANTED; }

    String ask(String what, String with) {
        switch (what) {
            case "timeline-on": m.runOnUiThread(this::on); break;
            case "timeline-off": Track.set(m, false); break;
            case "timeline-forget": Points.of(m).forget(); break;
            case "timeline-send": Points.of(m).send(); break;
            case "timeline-always": m.runOnUiThread(() -> m.requestPermissions(new String[]{Manifest.permission.ACCESS_BACKGROUND_LOCATION}, 3)); break;
            case "timeline-battery": m.runOnUiThread(() -> m.startActivity(new Intent(Settings.ACTION_REQUEST_IGNORE_BATTERY_OPTIMIZATIONS, Uri.parse("package:" + m.getPackageName())))); break;
            default:
        }
        return now();
    }

    void on() {
        if (!Track.may(m)) {
            m.requestPermissions(Build.VERSION.SDK_INT >= 33 ? new String[]{Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION, Manifest.permission.POST_NOTIFICATIONS}
                : new String[]{Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION}, 2);
            return;
        }
        Track.set(m, true);
        tell();
    }

    void tell() { m.js("window.phoneSays && phoneSays('timeline', " + now() + ")"); }

    void permitted(int code) { if (code == 2 && Track.may(m)) on(); else tell(); }

    void ready() { Points.of(m).send(); }

    void shown() {
        if (Main.keep(m).getBoolean("track", false) && Track.may(m) && Track.state.equals("off")) try { Track.set(m, true); } catch (RuntimeException e) { Track.state = "not-allowed"; }
        Points.of(m).send();
        tell();
    }

    void gone() { }
}

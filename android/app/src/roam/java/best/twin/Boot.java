package best.twin;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** After the phone was restarted, or the app updated: the timeline goes on if it was on. */
public class Boot extends BroadcastReceiver {
    @Override public void onReceive(Context c, Intent i) {
        if (Main.keep(c).getBoolean("track", false)) try { Track.set(c, true); } catch (RuntimeException e) { Track.state = "not-allowed"; }
    }
}

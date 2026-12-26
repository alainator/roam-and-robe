package best.twin;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ServiceInfo;
import android.hardware.Sensor;
import android.hardware.SensorManager;
import android.hardware.TriggerEvent;
import android.hardware.TriggerEventListener;
import android.location.Location;
import android.location.LocationListener;
import android.location.LocationManager;
import android.os.Build;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;

import java.util.ArrayDeque;

/**
 * The timeline. While the phone lies still nothing measures: the motion sensor, which the phone runs anyway, wakes this up when they set off. On the way there's a
 * place every 30 seconds; after 7 minutes in one spot that becomes a stay, and it sleeps again.
 */
public class Track extends Service implements LocationListener {
    static final long EVERY = 30_000, STAY = 7 * 60_000;
    static final float SPOT = 90;
    static volatile String state = "off";
    LocationManager places;
    SensorManager sensors;
    Sensor motion;
    boolean moving;
    long sent;
    final ArrayDeque<Location> recent = new ArrayDeque<>();
    final Handler clock = new Handler(Looper.getMainLooper());
    final TriggerEventListener wake = new TriggerEventListener() { @Override public void onTrigger(TriggerEvent e) { go(); } };
    final Runnable quiet = () -> { if (moving) rest(null); };       // (no place for a long time: in a building, in the metro)

    static boolean may(Context c) { return c.checkSelfPermission(android.Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED; }

    static void set(Context c, boolean on) {
        Main.keep(c).edit().putBoolean("track", on).apply();
        Intent i = new Intent(c, Track.class);
        if (on && may(c)) c.startForegroundService(i); else c.stopService(i);
    }

    @Override public int onStartCommand(Intent i, int f, int id) {
        NotificationManager n = getSystemService(NotificationManager.class);
        n.createNotificationChannel(new NotificationChannel("track", "Timeline", NotificationManager.IMPORTANCE_MIN));
        Notification s = new Notification.Builder(this, "track").setSmallIcon(R.drawable.pin).setContentTitle("Timeline is on").setContentText("Kept on this phone and your own server")
            .setContentIntent(PendingIntent.getActivity(this, 0, new Intent(this, Main.class).putExtra("at", "#more/timeline"), PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT)).setOngoing(true).build();
        try {
            if (Build.VERSION.SDK_INT >= 30) startForeground(1, s, ServiceInfo.FOREGROUND_SERVICE_TYPE_LOCATION); else startForeground(1, s);
        } catch (RuntimeException e) { state = "not-allowed"; stopSelf(); return START_NOT_STICKY; }
        if (places == null) {
            places = getSystemService(LocationManager.class);
            sensors = getSystemService(SensorManager.class);
            motion = sensors.getDefaultSensor(Sensor.TYPE_SIGNIFICANT_MOTION);
            go();
        }
        return START_STICKY;
    }

    void go() {
        if (moving || !may(this)) return;
        moving = true;
        state = "moving";
        recent.clear();
        try {
            String by = Build.VERSION.SDK_INT >= 31 && places.hasProvider(LocationManager.FUSED_PROVIDER) ? LocationManager.FUSED_PROVIDER : LocationManager.GPS_PROVIDER;
            places.requestLocationUpdates(by, EVERY, 0, this, Looper.getMainLooper());
        } catch (SecurityException | IllegalArgumentException e) { state = "not-allowed"; moving = false; return; }
        clock.removeCallbacks(quiet);
        clock.postDelayed(quiet, STAY * 2);
    }

    void rest(Location l) {
        moving = false;
        state = "still";
        places.removeUpdates(this);
        clock.removeCallbacks(quiet);
        if (l != null) Points.of(this).add(l, true);
        Points.of(this).send();
        if (motion == null || !sensors.requestTriggerSensor(wake, motion)) clock.postDelayed(this::go, 5 * 60_000);
    }

    @Override public void onLocationChanged(Location l) {
        if (!moving || l.getAccuracy() > 200 || l.getTime() < 1_600_000_000_000L) return;
        clock.removeCallbacks(quiet);
        clock.postDelayed(quiet, STAY * 2);
        Location was = recent.peekLast();
        if (was != null && l.getTime() <= was.getTime()) return;
        recent.add(l);
        while (recent.size() > 1 && l.getTime() - recent.peekFirst().getTime() > STAY + EVERY * 2) recent.removeFirst();
        Points.of(this).add(l, false);
        if (l.getTime() - sent > 10 * 60_000) { sent = l.getTime(); Points.of(this).send(); }
        if (l.getTime() - recent.peekFirst().getTime() < STAY) return;
        for (Location x : recent) if (x.distanceTo(l) > SPOT + Math.max(x.getAccuracy(), l.getAccuracy()) / 2) return;
        rest(l);
    }

    @Override public void onProviderDisabled(String p) { state = "location-off"; }

    @Override public void onProviderEnabled(String p) { state = moving ? "moving" : "still"; }

    @Override public void onStatusChanged(String p, int s, android.os.Bundle b) { }

    @Override public void onDestroy() {
        state = "off";
        clock.removeCallbacksAndMessages(null);
        if (places != null) places.removeUpdates(this);
        if (motion != null) sensors.cancelTriggerSensor(wake, motion);
        super.onDestroy();
    }

    @Override public IBinder onBind(Intent i) { return null; }
}

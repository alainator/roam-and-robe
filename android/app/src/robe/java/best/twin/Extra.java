package best.twin;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.AlertDialog;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothGatt;
import android.bluetooth.BluetoothGattCallback;
import android.bluetooth.BluetoothGattCharacteristic;
import android.bluetooth.BluetoothGattDescriptor;
import android.bluetooth.BluetoothGattService;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.bluetooth.le.ScanCallback;
import android.bluetooth.le.ScanResult;
import android.bluetooth.le.ScanSettings;
import android.content.pm.PackageManager;
import android.os.Build;
import android.util.Base64;
import android.widget.ArrayAdapter;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;
import java.util.UUID;

/** Robe's own: Bluetooth for the tape. A web view has none, so the page gets the few calls it uses of it (see phone.js) from here. */
@SuppressLint("MissingPermission")
class Extra {
    static final UUID SAYS = UUID.fromString("00002902-0000-1000-8000-00805f9b34fb");
    final Main m;
    BluetoothGatt gatt;
    BluetoothDevice dev;
    AlertDialog list;
    ScanCallback scan;
    String pending = "";

    Extra(Main m) { this.m = m; }

    BluetoothAdapter radio() { return m.getSystemService(BluetoothManager.class).getAdapter(); }

    String[] needs() { return Build.VERSION.SDK_INT >= 31 ? new String[]{Manifest.permission.BLUETOOTH_SCAN, Manifest.permission.BLUETOOTH_CONNECT} : new String[]{Manifest.permission.ACCESS_FINE_LOCATION}; }

    boolean may() { for (String p : needs()) if (m.checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) return false; return true; }

    void tell(String what, String more) { m.js("window.phoneSays && phoneSays(" + JSONObject.quote(what) + "," + (more == null ? "null" : JSONObject.quote(more)) + ")"); }

    String ask(String what, String with) {
        m.runOnUiThread(() -> {
            switch (what) {
                case "ble-pick": if (may()) pick(with); else { pending = with; m.requestPermissions(needs(), 4); } break;
                case "ble-connect": connect(); break;
                case "ble-listen": listen(with); break;
                case "ble-off": off(); break;
                default:
            }
        });
        return "";
    }

    void permitted(int code) { if (code == 4) { if (may()) pick(pending); else tell("ble-no", "NotAllowedError"); } }

    void pick(String with) {
        if (radio() == null || !radio().isEnabled() || radio().getBluetoothLeScanner() == null) { tell("ble-no", "NoBluetooth"); return; }
        List<String> names = new ArrayList<>();
        try { JSONArray a = new JSONObject(with).optJSONArray("names"); for (int i = 0; a != null && i < a.length(); i++) names.add(a.getString(i)); } catch (JSONException e) { return; }
        List<BluetoothDevice> found = new ArrayList<>();
        ArrayAdapter<String> rows = new ArrayAdapter<>(m, android.R.layout.simple_list_item_1);
        boolean[] chosen = {false};
        scan = new ScanCallback() {
            @Override public void onScanResult(int t, ScanResult r) {
                String n = r.getScanRecord() != null && r.getScanRecord().getDeviceName() != null ? r.getScanRecord().getDeviceName() : r.getDevice().getName();
                if (n == null || !names.isEmpty() && !names.contains(n) || found.contains(r.getDevice())) return;
                m.runOnUiThread(() -> { if (!found.contains(r.getDevice())) { found.add(r.getDevice()); rows.add(n); } });
            }
        };
        radio().getBluetoothLeScanner().startScan(null, new ScanSettings.Builder().setScanMode(ScanSettings.SCAN_MODE_LOW_LATENCY).build(), scan);
        list = new AlertDialog.Builder(m).setTitle("Looking for your tape…").setAdapter(rows, (d, i) -> { chosen[0] = true; dev = found.get(i); tell("ble-picked", rows.getItem(i)); })
            .setNegativeButton("Cancel", null).setOnDismissListener(d -> { quiet(); if (!chosen[0]) tell("ble-no", "NotFoundError"); }).show();
    }

    void quiet() { if (scan != null && radio() != null && radio().getBluetoothLeScanner() != null) radio().getBluetoothLeScanner().stopScan(scan); scan = null; }

    void connect() {
        if (dev == null) { tell("ble-gone", null); return; }
        if (gatt != null) { gatt.close(); gatt = null; }
        gatt = dev.connectGatt(m, false, new BluetoothGattCallback() {
            @Override public void onConnectionStateChange(BluetoothGatt g, int s, int state) {
                if (g != gatt && gatt != null) return;
                if (state == BluetoothProfile.STATE_CONNECTED) g.discoverServices();
                else if (state == BluetoothProfile.STATE_DISCONNECTED) { g.close(); if (g == gatt) gatt = null; tell("ble-gone", null); }
            }

            @Override public void onServicesDiscovered(BluetoothGatt g, int s) {
                JSONArray a = new JSONArray();
                for (BluetoothGattService x : g.getServices()) a.put(x.getUuid().toString());
                tell("ble-connected", a.toString());
            }

            @Override public void onDescriptorWrite(BluetoothGatt g, BluetoothGattDescriptor d, int s) { tell(s == BluetoothGatt.GATT_SUCCESS ? "ble-listening" : "ble-deaf", null); }

            @Override public void onCharacteristicChanged(BluetoothGatt g, BluetoothGattCharacteristic c) { byte[] v = c.getValue(); if (v != null) tell("ble-value", Base64.encodeToString(v, Base64.NO_WRAP)); }
        }, BluetoothDevice.TRANSPORT_LE);
        if (gatt == null) tell("ble-gone", null);
    }

    void listen(String with) {
        try {
            JSONObject o = new JSONObject(with);
            BluetoothGattService s = gatt == null ? null : gatt.getService(UUID.fromString(o.getString("service")));
            BluetoothGattCharacteristic c = s == null ? null : s.getCharacteristic(UUID.fromString(o.getString("characteristic")));
            BluetoothGattDescriptor d = c == null ? null : c.getDescriptor(SAYS);
            if (d == null) { tell("ble-deaf", null); return; }
            gatt.setCharacteristicNotification(c, true);
            d.setValue((c.getProperties() & BluetoothGattCharacteristic.PROPERTY_NOTIFY) != 0 ? BluetoothGattDescriptor.ENABLE_NOTIFICATION_VALUE : BluetoothGattDescriptor.ENABLE_INDICATION_VALUE);
            if (!gatt.writeDescriptor(d)) tell("ble-deaf", null);
        } catch (JSONException | IllegalArgumentException e) { tell("ble-deaf", null); }
    }

    void off() { quiet(); if (gatt != null) { gatt.disconnect(); gatt.close(); gatt = null; tell("ble-gone", null); } }

    void ready() { }

    void shown() { }

    void gone() { if (list != null) list.dismiss(); quiet(); if (gatt != null) { gatt.close(); gatt = null; } }
}

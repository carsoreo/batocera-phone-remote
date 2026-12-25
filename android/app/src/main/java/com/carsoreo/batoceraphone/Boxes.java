package com.carsoreo.batoceraphone;

import android.content.Context;
import android.database.Cursor;
import android.database.sqlite.SQLiteDatabase;
import android.net.Network;
import android.net.nsd.NsdManager;
import android.net.nsd.NsdServiceInfo;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.webkit.CookieManager;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.HttpURLConnection;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.InterfaceAddress;
import java.net.NetworkInterface;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayDeque;
import java.util.Collections;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.RejectedExecutionException;
import java.util.function.Consumer;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;

/** Which boxes there are at home, and whether one is ours. No screen in here; everything but Search waits for the
 * network. */
final class Boxes {
    static final int PORT = 8096;
    static final String COOKIE = "batocera_phone";
    private static final String KIND = "_batocera-phone._tcp", QUESTION = "batocera-phone?";
    private static final int PATIENCE = 2500, SEARCH = 5000, LONG = 200;

    /** place: "192.0.2.7:8096", always a number and a port. id and name are null for a box from before it told them */
    static final class Box {
        final String place, id, name;
        Box(String place, String id, String name) { this.place = place; this.id = id; this.name = name; }
    }

    private Boxes() { }

    /** What stands on its button. Its number is no secret, and any device can say that it is our box: when two say the
     * same number or the same name, both are shown, and where they are */
    static String label(Box one, java.util.Collection<Box> all) {
        String name = one.name == null ? one.place : one.name;
        for (Box other : all)
            if (!other.place.equals(one.place)
                    && (one.id != null && one.id.equals(other.id) || name.equals(other.name)))
                return name.equals(one.place) ? name : name + "\n" + one.place;
        return name;
    }

    /** the pass that the box at that place gave us, or null. It stays where the page keeps it, and is written down
     * nowhere else */
    static String pass(CookieManager cookies, String place) {
        String all = cookies.getCookie("http://" + place + "/");
        Matcher hit = Pattern.compile("(?:^|; *)" + COOKIE + "=([A-Za-z0-9_-]{1,100})").matcher(all == null ? "" : all);
        return hit.find() ? hit.group(1) : null;
    }

    static boolean atHome(InetAddress a) {
        return a instanceof Inet4Address && (a.isSiteLocalAddress() || a.isLinkLocalAddress());
    }

    /** the place for what somebody typed, or null when it is none at home */
    static String place(String typed) {
        String host = typed.trim().replaceFirst("^(?i)https?://", "").replaceFirst("/.*$", "");
        int port = PORT, colon = host.indexOf(':');
        try {
            if (colon >= 0) { port = Integer.parseInt(host.substring(colon + 1)); host = host.substring(0, colon); }
            if (host.isEmpty() || port < 1 || port > 65535) return null;
            for (InetAddress a : InetAddress.getAllByName(host)) if (atHome(a)) return a.getHostAddress() + ":" + port;
        } catch (IOException | NumberFormatException e) { /* no such name */ }
        return null;
    }

    /** over: the network to ask in, or null for the one that Android takes */
    static HttpURLConnection line(Network over, String place, String path) throws IOException {
        URL there = new URL("http://" + place + path);
        HttpURLConnection line = (HttpURLConnection) (over == null
                ? there.openConnection(java.net.Proxy.NO_PROXY) : over.openConnection(there, java.net.Proxy.NO_PROXY));
        line.setConnectTimeout(PATIENCE);
        line.setReadTimeout(PATIENCE);
        line.setInstanceFollowRedirects(false);
        line.setUseCaches(false);
        return line;
    }

    static JSONObject json(HttpURLConnection line) throws IOException, JSONException {
        return new JSONObject(new String(all(line, 16384), StandardCharsets.UTF_8));
    }

    /** the whole answer. IOException when it is longer than that */
    static byte[] all(HttpURLConnection line, int most) throws IOException {
        try (InputStream in = line.getInputStream()) {
            ByteArrayOutputStream said = new ByteArrayOutputStream();
            byte[] part = new byte[4096];
            for (int n; (n = in.read(part)) > 0; ) {
                said.write(part, 0, n);
                if (said.size() > most) throw new IOException("too long");
            }
            return said.toByteArray();
        }
    }

    /** the box that answers there, or null */
    static Box at(String place) {
        HttpURLConnection line = null;
        try {
            line = line(null, place, "/api/box");
            if (line.getResponseCode() == 404 && String.valueOf(line.getHeaderField("Server")).startsWith("remote"))
                return new Box(place, null, null);
            if (line.getResponseCode() != 200) return null;
            JSONObject said = json(line);
            if (!"batoceraphone".equals(said.optString("remote")) || !said.optString("id").matches("[0-9a-f]{16}"))
                return null;
            String name = said.optString("name").replaceAll("\\p{C}+", " ").trim();
            return new Box(place, said.getString("id"),
                    name.isEmpty() ? null : name.substring(0, Math.min(40, name.length())));
        } catch (IOException | JSONException e) { return null; }
        finally { if (line != null) line.disconnect(); }
    }

    /** Does the box at that place know our pass? Any device can say that it is our box, and would get the pass for it.
     * So it has to show that it knows it already, for the very address we asked at. The pass itself is not sent. */
    static boolean knows(String place, String pass) { return Boolean.TRUE.equals(proof(null, place, pass)); }

    /** the same, and null when nobody answers there */
    static Boolean proof(Network over, String place, String pass) {
        HttpURLConnection line = null;
        try {
            byte[] fresh = new byte[16];
            new SecureRandom().nextBytes(fresh);
            String sign = hex(fresh), mark = hash(pass);
            line = line(over, place, "/api/known");
            line.setDoOutput(true);
            line.setRequestProperty("Content-Type", "application/json");
            line.getOutputStream().write(new JSONObject().put("who", hash("who " + mark)).put("sign", sign)
                    .toString().getBytes(StandardCharsets.UTF_8));
            if (line.getResponseCode() != 200) return false;
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(mark.getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
            String proof = hex(mac.doFinal((sign + " " + place).getBytes(StandardCharsets.UTF_8)));
            return MessageDigest.isEqual(
                    proof.getBytes(StandardCharsets.UTF_8),
                    json(line).optString("proof").getBytes(StandardCharsets.UTF_8));
        } catch (IOException e) { return null; }
        catch (JSONException | GeneralSecurityException e) { return false; }
        finally { if (line != null) line.disconnect(); }
    }

    private static String hash(String text) throws GeneralSecurityException {
        return hex(MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
    }

    private static String hex(byte[] data) {
        StringBuilder out = new StringBuilder();
        for (byte b : data) out.append(String.format("%02x", b));
        return out.toString();
    }

    /** Up to version 1.1 the address was built in and nothing was written down. A phone that was let in has the box's
     * pass, and the browser inside the app knows from which address it came. To be called before there is a WebView.
     * Null for a new install. */
    static String fromBefore(Context app) {
        File cookies = find(new File(app.getApplicationInfo().dataDir, "app_webview"), 3);
        if (cookies == null) return null;
        // a copy: Android deletes a database that it finds damaged
        File copy = new File(app.getCacheDir(), "before");
        String[] ends = {"", "-wal", "-journal"};
        try {
            for (String end : ends) {
                File from = new File(cookies.getPath() + end);
                if (from.exists())
                    Files.copy(from.toPath(), new File(copy.getPath() + end).toPath(),
                            java.nio.file.StandardCopyOption.REPLACE_EXISTING);
            }
            try (SQLiteDatabase base = SQLiteDatabase.openDatabase(copy.getPath(), null,
                    SQLiteDatabase.OPEN_READWRITE | SQLiteDatabase.NO_LOCALIZED_COLLATORS);
                 Cursor row = base.rawQuery(
                         "SELECT host_key FROM cookies WHERE name = ? ORDER BY last_access_utc DESC LIMIT 1",
                         new String[]{COOKIE})) {
                String host = row.moveToFirst() ? row.getString(0) : "";
                return host.matches("[0-9.]{7,15}") ? place(host) : null;
            }
        } catch (IOException | RuntimeException e) { return null; }
        finally {
            for (String end : new String[]{"", "-wal", "-journal", "-shm"}) new File(copy.getPath() + end).delete();
        }
    }

    private static File find(File folder, int deep) {
        File[] all = folder.listFiles();
        if (all == null) return null;
        for (File f : all) if (f.isFile() && f.getName().equals("Cookies")) return f;
        if (deep > 0)
            for (File f : all) if (f.isDirectory()) { File hit = find(f, deep - 1); if (hit != null) return hit; }
        return null;
    }

    /** Looks around for some seconds, in two ways: a small question to everybody, and Android's own search for
     * services. Tells of each place once: one that says it is our box must not hide the real one. */
    static final class Search {
        private final Handler screen = new Handler(Looper.getMainLooper());
        private final ExecutorService work = Executors.newCachedThreadPool();
        private final Set<String> seen = Collections.newSetFromMap(new ConcurrentHashMap<>());
        private final Consumer<Box> found;
        private final NsdManager services;
        private NsdManager.DiscoveryListener ear;
        private final ArrayDeque<NsdServiceInfo> names = new ArrayDeque<>();
        private boolean asking;
        private volatile boolean over;

        /** also: one more place to ask, for a virtual phone, which hears nothing of the network. done: nothing more
         * will come */
        Search(Context app, String also, Consumer<Box> found, Runnable done) {
            this.found = found;
            services = (NsdManager) app.getSystemService(Context.NSD_SERVICE);
            if (!also.isEmpty()) maybe(also);
            work.execute(this::ask);
            listen();
            screen.postDelayed(() -> { if (!over) { stop(); done.run(); } }, SEARCH + PATIENCE);
        }

        void stop() {
            over = true;
            work.shutdownNow();
            if (ear != null)
                try {
                    services.stopServiceDiscovery(ear);
                } catch (IllegalArgumentException e) { /* it had not begun */ }
            ear = null;
        }

        private void maybe(String place) {
            if (over || !seen.add(place)) return;
            try {
                work.execute(() -> {
                    Box box = at(place);
                    if (box == null) seen.remove(place);
                    else screen.post(() -> { if (!over) found.accept(box); });
                });
            } catch (RejectedExecutionException e) { /* stopped just now */ }
        }

        private void ask() {
            byte[] fresh = new byte[8];
            new SecureRandom().nextBytes(fresh);
            String sign = hex(fresh);
            byte[] question = java.util.Arrays.copyOf((QUESTION + sign).getBytes(StandardCharsets.UTF_8), LONG);
            try (DatagramSocket door = new DatagramSocket()) {
                door.setBroadcast(true);
                door.setSoTimeout(250);
                long began = System.nanoTime();
                int asked = 0;
                for (long ms; !over && (ms = (System.nanoTime() - began) / 1000000) < SEARCH; ) {
                    if (ms >= asked * 800L) { asked++; shout(door, question); }          // Wi-Fi loses some
                    DatagramPacket said = new DatagramPacket(new byte[512], 512);
                    try { door.receive(said); } catch (SocketTimeoutException e) { continue; }
                    try {
                        JSONObject answer =
                                new JSONObject(new String(said.getData(), 0, said.getLength(), StandardCharsets.UTF_8));
                        int port = answer.optInt("port");
                        if (sign.equals(answer.optString("remote")) && atHome(said.getAddress()) && port > 0
                                && port < 65536)
                            maybe(said.getAddress().getHostAddress() + ":" + port);
                    } catch (JSONException e) { /* somebody else's */ }
                }
            } catch (IOException e) { /* no network: the other way finds nothing either */ }
        }

        private static void shout(DatagramSocket door, byte[] question) throws IOException {
            for (NetworkInterface net : Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!net.isUp() || net.isLoopback() || net.isPointToPoint()) continue;
                for (InterfaceAddress a : net.getInterfaceAddresses())
                    if (a.getBroadcast() != null && atHome(a.getAddress()))
                        try {
                            door.send(new DatagramPacket(question, question.length,
                                    new InetSocketAddress(a.getBroadcast(), PORT)));
                        } catch (IOException e) { /* the next one */ }
            }
        }

        private void listen() {
            if (services == null) return;
            ear = new NsdManager.DiscoveryListener() {
                @Override public void onServiceFound(NsdServiceInfo one) {
                    screen.post(() -> { names.add(one); next(); });
                }
                @Override public void onServiceLost(NsdServiceInfo one) { }
                @Override public void onDiscoveryStarted(String kind) { }
                @Override public void onDiscoveryStopped(String kind) { }
                @Override public void onStartDiscoveryFailed(String kind, int why) { screen.post(() -> ear = null); }
                @Override public void onStopDiscoveryFailed(String kind, int why) { }
            };
            try {
                services.discoverServices(KIND, NsdManager.PROTOCOL_DNS_SD, ear);
            } catch (RuntimeException e) { ear = null; }
        }

        /** one name after the other: Android refuses to look up two at once */
        @SuppressWarnings("deprecation")
        private void next() {
            if (over || asking || names.isEmpty()) return;
            asking = true;
            services.resolveService(names.poll(), new NsdManager.ResolveListener() {
                @Override public void onResolveFailed(NsdServiceInfo one, int why) { screen.post(this::end); }
                @Override public void onServiceResolved(NsdServiceInfo one) {
                    if (Build.VERSION.SDK_INT >= 34)
                        for (InetAddress a : one.getHostAddresses()) place(a, one.getPort());
                    else place(one.getHost(), one.getPort());
                    screen.post(this::end);
                }
                private void place(InetAddress a, int port) {
                    if (a != null && atHome(a)) maybe(a.getHostAddress() + ":" + port);
                }
                private void end() { asking = false; next(); }
            });
        }
    }
}

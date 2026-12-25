package com.carsoreo.batoceraphone;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.SystemClock;

import org.json.JSONException;
import org.json.JSONObject;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.function.Supplier;

/** Our box, asked while its page is closed. For one thread; everything in here waits for the network. Nothing stays
 * open between two questions.
 *
 * The app asks by itself, in whatever Wi-Fi the phone is in: so in each of them the box first shows that it knows our
 * pass (Boxes.proof), and only then the pass is sent there. */
final class Line {
    private static final int ANSWER = 5000, COVER = 4000000, WIDE = 800;
    private static final String TMDB = "https://image.tmdb.org/t/p/";

    private final ConnectivityManager networks;
    private final String place;
    private final Supplier<String> pass;
    private final Gate gate = new Gate((network, there, ours) -> Boxes.proof((Network) network, there, ours));
    /** the network and the pass that the gate let through last; proven is null after a question that failed */
    private Network where;
    private String proven;
    /** old: a box from before /api/on. boxLoud: its owner wants the box's volume, not the TV's */
    private boolean old, boxLoud;

    /** pass: the one that the box gave us, or null. Asked for each time */
    Line(Context app, String place, Supplier<String> pass) {
        networks = app.getSystemService(ConnectivityManager.class);
        this.place = place;
        this.pass = pass;
    }

    /** the Wi-Fi, a cable, or a way home from elsewhere; null when there is none. Never the mobile network: the box is
     * not there */
    @SuppressWarnings("deprecation")
    private Network home() {
        Network now = networks.getActiveNetwork();
        if (has(now, NetworkCapabilities.TRANSPORT_WIFI, NetworkCapabilities.TRANSPORT_ETHERNET,
                NetworkCapabilities.TRANSPORT_VPN))
            return now;
        // a Wi-Fi without internet, beside the mobile network
        for (Network one : networks.getAllNetworks())
            if (has(one, NetworkCapabilities.TRANSPORT_WIFI, NetworkCapabilities.TRANSPORT_ETHERNET)) return one;
        return null;
    }

    private boolean has(Network one, int... ways) {
        NetworkCapabilities can = one == null ? null : networks.getNetworkCapabilities(one);
        if (can != null) for (int way : ways) if (can.hasTransport(way)) return true;
        return false;
    }

    /** what is on */
    Now ask() {
        Network home = home();
        String ours = pass.get();
        if (ours == null) return Now.STRANGER;
        if (home == null) return Now.SILENT;
        try {
            Gate.Answer may = gate.ask(home, place, ours, SystemClock.elapsedRealtime());
            if (may != Gate.Answer.OPEN) {
                proven = null;
                return may == Gate.Answer.SILENT ? Now.SILENT : Now.STRANGER;
            }
            if (proven == null) old = false;
            where = home; proven = ours;
            JSONObject said = old ? null : talk(ours, "/api/on", null);
            if (said == null) {
                if (!old) { old = true; boxLoud = wantsItsOwn(); }
                said = talk(ours, "/api/state", null);
            }
            return said == null ? Now.STRANGER : Now.of(said, boxLoud);
        } catch (Refused e) { fail(); return e.status == 401 ? Now.STRANGER : Now.SILENT; }
        catch (IOException | JSONException e) { fail(); return Now.SILENT; }
    }

    private void fail() { proven = null; gate.shut(); }

    /** the box has to show again that it is ours. Does not wait */
    void anew() { gate.shut(); }

    /** does the owner of an old box want its own volume? It says so to its page */
    private boolean wantsItsOwn() {
        HttpURLConnection line = null;
        try {
            line = Boxes.line(where, place, "/words.js");
            return line.getResponseCode() == 200
                    && new String(Boxes.all(line, 100000), StandardCharsets.UTF_8).contains("\"volume\": \"box\"");
        } catch (IOException e) { return false; }
        finally { if (line != null) line.disconnect(); }
    }

    /** What somebody pressed: "play", "pause", "stop", "louder", "quieter" or "to", for what this phone showed then.
     * What is on after it; null after the volume and after winding, which are not asked for again. to: where to, in
     * milliseconds */
    Now press(String what, Now shown, long to) {
        boolean loud = what.equals("louder") || what.equals("quieter");
        Now now = shown;
        // it may have been paused at the TV meanwhile, and the box knows only one word for both
        boolean winds = what.equals("to"), quick = loud || winds;
        if (!quick || proven == null) { now = ask(); if (now.kind != Now.Kind.ON) return now; }
        String ours = proven;
        try {
            JSONObject said = new JSONObject();
            if (loud && now.tv) talk(ours, "/api/key", said.put("to", "tv").put("key", what));
            else if (loud) talk(ours, "/api/control", said.put("what", what));
            else if (winds)
                talk(ours, "/api/control", said.put("what", "seek").put("to", to / 1000.0).put("on", shown.key));
            // this and nothing else: the box refuses when something else is on by now
            else if (what.equals("stop")) talk(ours, "/api/control", said.put("what", "stop").put("stop", shown.key));
            else if (!now.game && now.paused == what.equals("play"))
                talk(ours, "/api/control", said.put("what", "pause"));
            else return now;
        } catch (Refused | JSONException e) { /* what is on now tells it */ }
        catch (IOException e) { fail(); }
        return quick ? null : ask();
    }

    /** the box's answer; null when it does not know that question */
    private JSONObject talk(String ours, String path, JSONObject body) throws IOException, JSONException {
        HttpURLConnection line = Boxes.line(where, place, path);
        try {
            line.setReadTimeout(ANSWER);
            line.setRequestProperty("Cookie", Boxes.COOKIE + "=" + ours);
            line.setRequestProperty("Accept-Language", Locale.getDefault().toLanguageTag());
            line.setRequestProperty("Connection", "close");
            if (body != null) {
                line.setDoOutput(true);
                line.setRequestProperty("Content-Type", "application/json");
                line.getOutputStream().write(body.toString().getBytes(StandardCharsets.UTF_8));
            }
            int status = line.getResponseCode();
            if (status == 404 && body == null) return null;
            if (status != 200) throw new Refused(status);
            return Boxes.json(line);
        } finally { line.disconnect(); }
    }

    /** The picture at an address that the box said: one of its own, or a poster at TMDB as on its page. Null when there
     * is none */
    Bitmap picture(String address) {
        HttpURLConnection line = null;
        try {
            if (address.startsWith("api/picture?") && proven != null) {
                line = Boxes.line(where, place, "/" + address);
                line.setRequestProperty("Cookie", Boxes.COOKIE + "=" + proven);
            } else if (address.startsWith(TMDB)) {
                line = (HttpURLConnection) new URL(address).openConnection();
                line.setConnectTimeout(ANSWER);
                line.setInstanceFollowRedirects(false);
            } else return null;
            line.setReadTimeout(ANSWER);
            line.setRequestProperty("Connection", "close");
            if (line.getResponseCode() != 200) return null;
            byte[] all = Boxes.all(line, COVER);
            BitmapFactory.Options how = new BitmapFactory.Options();
            how.inJustDecodeBounds = true;
            BitmapFactory.decodeByteArray(all, 0, all.length, how);
            how.inJustDecodeBounds = false;
            for (how.inSampleSize = 1; Math.max(how.outWidth, how.outHeight) / (how.inSampleSize * 2) >= WIDE; )
                how.inSampleSize *= 2;
            return BitmapFactory.decodeByteArray(all, 0, all.length, how);
        } catch (IOException e) { return null; }
        finally { if (line != null) line.disconnect(); }
    }

    private static final class Refused extends IOException {
        final int status;
        Refused(int status) { super("" + status); this.status = status; }
    }
}

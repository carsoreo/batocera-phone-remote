package com.carsoreo.batoceraphone;

import android.app.AlarmManager;
import android.app.KeyguardManager;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.graphics.Bitmap;
import android.graphics.drawable.Icon;
import android.media.MediaMetadata;
import android.media.VolumeProvider;
import android.media.session.MediaSession;
import android.media.session.PlaybackState;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.os.PowerManager;
import android.os.SystemClock;
import android.provider.Settings;
import android.webkit.CookieManager;

import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** What is on, on the lock screen and among the notifications: Android's own controls for something that plays
 * elsewhere, so the volume keys move the box's volume, too, on the locked phone as well. Laid out as people know it from
 * other players: Play or Pause as the large button, some seconds back and on beside the bar, and nothing that could end a
 * film: that is in the app, one tap on the player away. A game has nothing to wind and no pause, only Quit, at the edge.
 *
 * It begins only from the app, when something is started here or the app is opened while something is on, and ends by
 * itself: Pace says when. In between it holds nothing open and keeps nothing awake. It is there only while something is
 * on, for the keys: Android stops an app that is not on the screen, and with it what answers them. */
public final class Watch extends Service {
    private static final String BEGIN = "begin", WISHED = "wished", GONE = "gone", CHANNEL = "on", WANTED = "controls";
    private static final int NOTE = 1, SURE = 5000, BOUNCE = 500, BACK = -10000, ON = 30000, SETTLES = 400;
    /** Android fills these two places with the next best button, unless it is told that they stay empty */
    private static final String[] EMPTY = {"android.media.playback.ALWAYS_RESERVE_SPACE_FOR.ACTION_SKIP_TO_PREVIOUS",
            "android.media.playback.ALWAYS_RESERVE_SPACE_FOR.ACTION_SKIP_TO_NEXT"};

    private static Watch here;

    // ---- on and off

    private static SharedPreferences notes(Context c) { return c.getSharedPreferences("box", MODE_PRIVATE); }

    /** did somebody switch it on, and may the app show it? */
    static boolean wanted(Context c) {
        NotificationManager all = c.getSystemService(NotificationManager.class);
        NotificationChannel ours = all.getNotificationChannel(CHANNEL);
        return notes(c).getBoolean(WANTED, false) && all.areNotificationsEnabled()
                && (ours == null || ours.getImportance() != NotificationManager.IMPORTANCE_NONE);
    }

    static void want(Context c, boolean on) {
        notes(c).edit().putBoolean(WANTED, on).apply();
        if (on) channel(c); else end();
    }

    private static void channel(Context c) {
        NotificationChannel one =
                new NotificationChannel(CHANNEL, c.getString(R.string.controls), NotificationManager.IMPORTANCE_LOW);
        one.setShowBadge(false);
        c.getSystemService(NotificationManager.class).createNotificationChannel(one);
    }

    /** To be called while the app is on the screen: later Android refuses it. wished: something was just started or
     * pressed */
    static void begin(Context c, boolean wished) {
        if (!wanted(c)) return;
        try { c.startService(new Intent(BEGIN, null, c, Watch.class).putExtra(WISHED, wished)); }
        catch (IllegalStateException e) { /* it is not on the screen any more */ }
    }

    static void end() { if (here != null) here.stop(); }
    static boolean runs() { return here != null; }

    // ---- the service

    private final Handler clock = new Handler(Looper.getMainLooper());
    /** posters: they come from the internet, and what somebody presses does not wait for that */
    private final ExecutorService work = Executors.newSingleThreadExecutor(),
            posters = Executors.newSingleThreadExecutor();
    private final Pace pace = new Pace();
    private final Reel reel = new Reel();
    private final Runnable next = this::ask, calm = this::calm, wind = this::wind,
            settled = () -> { winding = false; ask(); };
    private final AlarmManager.OnAlarmListener dark = this::ask;
    private Line line;
    private Now now;
    private MediaSession session;
    private VolumeProvider volume;
    private String cover = "", drawn = "";
    /** presses: how many the box has not answered yet; louds: those of them for the volume */
    private int tries, presses, louds;
    /** winding: until the box has done it, what it says of the place is old. places: Android's list of places to play to */
    private boolean winding, missed;
    /** what was on when the box fell silent */
    private Now last;
    private long target;
    private int pull;
    private final Runnable pulled = this::pulled;
    private Object places;
    private Bitmap art;
    /** asking: the answer is on its way. lit: the screen is on. covered: the lock screen is before everything */
    private boolean asking, fetching, lit, covered, over;
    /** what stands under the name for some seconds; and what a second press on Quit would end */
    private String note = "", sure = "";
    private long sureSince;
    /** counts up when the bar has to be set anew; in between it runs by itself */
    private int moved;

    @Override public IBinder onBind(Intent why) { return null; }

    @Override public void onCreate() {
        super.onCreate();
        here = this;
        String place = notes(this).getString("place", null);
        CookieManager cookies = CookieManager.getInstance();          // the pass stays where the page keeps it
        line = new Line(this, place, () -> place == null ? null : Boxes.pass(cookies, place));
        lit = getSystemService(PowerManager.class).isInteractive();
        covered = !lit || getSystemService(KeyguardManager.class).isKeyguardLocked();
        IntentFilter screen = new IntentFilter(Intent.ACTION_SCREEN_ON);
        screen.addAction(Intent.ACTION_SCREEN_OFF);
        screen.addAction(Intent.ACTION_USER_PRESENT);
        registerReceiver(eyes, screen);
        getSystemService(ConnectivityManager.class).registerNetworkCallback(new NetworkRequest.Builder()
                .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                .addTransportType(NetworkCapabilities.TRANSPORT_WIFI).build(), wifi, clock);
    }

    @Override public int onStartCommand(Intent why, int flags, int number) {
        String what = why == null ? GONE : String.valueOf(why.getAction());
        // it ended while this was on its way: a new one
        if (over && what.equals(BEGIN)) {
            try { startService(why); } catch (IllegalStateException e) { /* it is not on the screen any more */ }
        }
        else if (what.equals(GONE) || !wanted(this)) stop();
        else if (what.equals(BEGIN)) {
            line.anew();
            if (places != null) ((Route.Choice) places).again();
            pace.use(why.getBooleanExtra(WISHED, false), SystemClock.elapsedRealtime());
            ask();
        }
        else if (now == null) stop();          // pressed just as the one before ended
        else pressed(what);
        return START_NOT_STICKY;
    }

    private void stop() {
        if (over) return;
        over = true;
        stopForeground(STOP_FOREGROUND_REMOVE);
        stopSelf();
    }

    @Override public void onDestroy() {
        over = true;
        if (here == this) here = null;
        clock.removeCallbacksAndMessages(null);
        getSystemService(AlarmManager.class).cancel(dark);
        unregisterReceiver(eyes);
        getSystemService(ConnectivityManager.class).unregisterNetworkCallback(wifi);
        work.shutdownNow();
        posters.shutdownNow();
        if (places != null) ((Route.Choice) places).leave();
        if (session != null) session.release();
        super.onDestroy();
    }

    // ---- when it asks

    private final BroadcastReceiver eyes = new BroadcastReceiver() {
        @Override public void onReceive(Context c, Intent what) {
            boolean on = !Intent.ACTION_SCREEN_OFF.equals(what.getAction());
            if (on != lit) pace.light();
            lit = on;
            covered = !on
                    || !Intent.ACTION_USER_PRESENT.equals(what.getAction())
                    && getSystemService(KeyguardManager.class).isKeyguardLocked();
            draw();
            if (Intent.ACTION_SCREEN_ON.equals(what.getAction())) {
                line.anew();
                ask();
            } else if (!on) later(Pace.DARK);
        }
    };

    private final ConnectivityManager.NetworkCallback wifi = new ConnectivityManager.NetworkCallback() {
        @Override public void onAvailable(Network one) {
            if (lit && now != null && now.kind == Now.Kind.SILENT) again();
        }
        @Override public void onLost(Network one) { if (lit && now != null) again(); }
        private void again() { clock.removeCallbacks(next); clock.postDelayed(next, 500); }
    };

    /** The clock of the app stands still while the phone sleeps, and nothing wakes the phone for this: in the dark an
     * alarm that waits until it is awake anyway */
    private void later(long wait) {
        AlarmManager alarms = getSystemService(AlarmManager.class);
        clock.removeCallbacks(next);
        alarms.cancel(dark);
        if (lit || wait <= Pace.LIT)
            clock.postDelayed(next, wait);
        else alarms.set(AlarmManager.ELAPSED_REALTIME, SystemClock.elapsedRealtime() + wait, "on", dark, clock);
    }

    private void ask() {
        if (asking || over) return;
        asking = true;
        work.execute(() -> { Now said = line.ask(); clock.post(() -> { asking = false; took(said); }); });
    }

    private void took(Now said) {
        if (over) return;
        long at = SystemClock.elapsedRealtime();
        // Kodi was slow once: the bar and the episode's name stay until the next answer, which comes soon
        boolean blind = !missed && now != null && now.told && !said.told && said.kind == Now.Kind.ON
                && said.key.equals(now.key), news = pace.isNews(said, at) && !blind;
        missed = blind;
        long wait = pace.after(said, lit, at);
        if (wait == Pace.END) { stop(); return; }
        if (blind) wait = Math.min(wait, Pace.FAST);
        if (news) {
            boolean another = now == null || !now.key.equals(said.key);
            now = said;
            if (said.kind != Now.Kind.SILENT) last = said.kind == Now.Kind.ON ? said : null;
            if (another) { winding = false; clock.removeCallbacks(wind); clock.removeCallbacks(settled); }
            if (!winding && reel.take(said.at, said.length, said.paused || said.waits || said.kind != Now.Kind.ON,
                    another, at))
                moved++;
            if (!sure.isEmpty() && !said.key.equals(sure)) note = sure = "";
        }
        draw();
        if (over) return;
        if (now != null) picture();
        later(wait);
    }

    // ---- what somebody pressed

    /** a button of ours */
    private void pressed(String what) {
        if (what.equals("back")) wind(true, BACK); else if (what.equals("on")) wind(true, ON); else press(what);
    }

    private void press(String what) {
        Now shown = now;
        boolean loud = what.equals("louder") || what.equals("quieter");
        if (shown == null || shown.kind != Now.Kind.ON && !(loud && shown.kind == Now.Kind.STARTING) || over) return;
        if (what.equals("stop") && shown.game && !agreed(shown)) return;
        // somebody holds the volume key, or the TV does not answer: Pause and Stop do not wait behind that
        if (loud && louds >= (shown.tv && shown.level < 0 ? 1 : 5)) return;
        if (loud) louds++;
        presses++;
        pace.use(true, SystemClock.elapsedRealtime());
        if (volume != null && shown.level >= 0 && loud)
            volume.setCurrentVolume(Math.max(0, Math.min(shown.most,
                    volume.getCurrentVolume() + (what.equals("louder") ? 1 : -1) * (shown.tv ? 1 : 5))));
        work.execute(() -> {
            Now after = line.press(what, shown, 0);
            clock.post(() -> {
                if (loud) louds--;
                if (--presses == 0 && !over) { if (after != null) took(after); else later(1500); }
            });
        });
    }

    /** Winding is seen at once. Several taps in a row are one way to go, and the box hears of it when the finger rests */
    private void wind(boolean by, long far) {
        if (now == null || now.kind != Now.Kind.ON || !reel.bar() || over) return;
        long at = SystemClock.elapsedRealtime();
        if (by && far > 0 && reel.ends(at)) return;          // the box would go back
        target = by ? reel.by(far, at) : reel.to(far, at);
        winding = true;
        moved++;
        draw();
        clock.removeCallbacks(settled);
        clock.removeCallbacks(wind);
        clock.postDelayed(wind, SETTLES);
    }

    private void wind() {
        Now shown = now;
        long to = target;
        pace.use(true, SystemClock.elapsedRealtime());
        work.execute(() -> {
            line.press("to", shown, to);
            // Kodi needs a moment: asked at once it would still say the old place
            clock.post(() -> { if (!over && target == to) clock.postDelayed(settled, 1500); });
        });
    }

    /** What a game has not saved is lost: it ends at the second press, as the page asks first, and only when the phone
     * is not locked. */
    private boolean agreed(Now game) {
        if (getSystemService(KeyguardManager.class).isDeviceLocked()) {
            say(getString(R.string.unlock), "");
            return false;
        }
        long since = SystemClock.elapsedRealtime() - sureSince;
        if (sure.equals(game.key) && since < BOUNCE) return false;          // a finger that trembles, not an answer
        if (sure.equals(game.key) && since < SURE) { calm(); return true; }
        sureSince = SystemClock.elapsedRealtime();
        say(getString(R.string.press_again), game.key);
        return false;
    }

    private void say(String words, String about) {
        note = words;
        sure = about;
        draw();
        clock.removeCallbacks(calm);
        clock.postDelayed(calm, SURE);
    }

    private void calm() { note = sure = ""; clock.removeCallbacks(calm); draw(); }

    // ---- what is seen

    /** Does the owner hide what notifications say while the phone is locked? Android shows a title and a picture there
     * all the same, so they are left out here */
    private boolean secret() {
        if (!covered) return false;
        NotificationChannel ours = getSystemService(NotificationManager.class).getNotificationChannel(CHANNEL);
        if (ours != null
                && (ours.getLockscreenVisibility() == Notification.VISIBILITY_PRIVATE
                || ours.getLockscreenVisibility() == Notification.VISIBILITY_SECRET))
            return true;
        try {
            return Settings.Secure.getInt(getContentResolver(), "lock_screen_allow_private_notifications", 1) == 0
                    || Settings.Secure.getInt(getContentResolver(), "lock_screen_show_notifications", 1) == 0;
        }
        catch (SecurityException e) { return true; }
    }

    private void draw() {
        if (now == null || over) return;
        Now n = now;
        boolean secret = secret(), on = n.kind == Now.Kind.ON, starting = n.kind == Now.Kind.STARTING,
                film = on && !n.game, bar = film && reel.bar();
        String box = notes(this).getString("name", null),
                name = box == null ? getApplicationInfo().loadLabel(getPackageManager()).toString() : box;
        // without an answer it stays the player of what was on, and says so: only what can be pressed is gone
        Now seenLast = n.kind == Now.Kind.SILENT && last != null ? last : on ? n : null;
        String title = secret || seenLast == null && !starting ? name : starting ? n.name : seenLast.title;
        if (title.isEmpty()) title = name;
        if (!sure.isEmpty()) title = secret ? getString(R.string.quit) : getString(R.string.quit_it, n.name);
        // no "Paused" here: the button says it, and the show's name would go and come again
        String under = !note.isEmpty() ? note
                : starting ? secret ? getString(R.string.starting) : n.says
                : on ? secret ? getString(R.string.playing) : n.under.isEmpty() && Build.VERSION.SDK_INT < 30 ? name : n.under
                : getString(n.kind == Now.Kind.SILENT ? R.string.silent : R.string.nothing);
        Bitmap seen = seenLast != null && !secret && seenLast.picture.equals(cover) ? art : null;
        String all = n.kind + "|" + n.paused + n.waits + n.game + n.tv + n.most + "|" + title + "|" + under + "|"
                + (seen == null ? 0 : seen.hashCode()) + "|" + sure + "|" + bar + moved;
        if (volume != null && on && presses == 0 && n.level >= 0 && volume.getCurrentVolume() != n.level
                && volume.getMaxVolume() == n.most)
            volume.setCurrentVolume(n.level);
        if (on && Build.VERSION.SDK_INT >= 30) Route.loud(n.level, n.most);
        if (all.equals(drawn)) return;
        drawn = all;

        if (session == null) {
            session = new MediaSession(this, "on");
            session.setCallback(hands, clock);
            session.setSessionActivity(app());
            if (Build.VERSION.SDK_INT >= 30) places = new Route.Choice(this, name);
        }
        if (volume == null || volume.getMaxVolume() != n.most) {
            volume = loud(n);
            session.setPlaybackToRemote(volume);
        }
        Bundle room = new Bundle();
        for (String place : EMPTY) room.putBoolean(place, !bar);
        session.setExtras(room);
        MediaMetadata.Builder about = new MediaMetadata.Builder()
                .putString(MediaMetadata.METADATA_KEY_TITLE, title)
                .putString(MediaMetadata.METADATA_KEY_ARTIST, under);
        if (bar) about.putLong(MediaMetadata.METADATA_KEY_DURATION, reel.length());
        if (seen != null) about.putBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART, seen);
        session.setMetadata(about.build());
        long can = !film ? 0
                : PlaybackState.ACTION_PLAY_PAUSE | PlaybackState.ACTION_PLAY | PlaybackState.ACTION_PAUSE
                | (bar ? PlaybackState.ACTION_SEEK_TO : 0), at = SystemClock.elapsedRealtime();
        boolean runs = on && !n.paused && !n.waits;
        PlaybackState.Builder state = new PlaybackState.Builder().setActions(can)
                .setState(starting || n.waits ? PlaybackState.STATE_BUFFERING : !on ? PlaybackState.STATE_NONE
                        : runs ? PlaybackState.STATE_PLAYING : PlaybackState.STATE_PAUSED,
                        bar ? reel.now(at) : PlaybackState.PLAYBACK_POSITION_UNKNOWN, bar && runs ? 1 : 0, at);
        if (bar)
            state.addCustomAction("back", getString(R.string.back), R.drawable.s_back)
                    .addCustomAction("on", getString(R.string.on), R.drawable.s_on);
        int quit = sure.isEmpty() ? R.drawable.s_stop : R.drawable.s_sure;
        if (on && n.game) state.addCustomAction("stop", sure.isEmpty() ? getString(R.string.quit) : title, quit);
        session.setPlaybackState(state.build());
        session.setActive(true);

        Notification.MediaStyle look = new Notification.MediaStyle().setMediaSession(session.getSessionToken());
        Notification.Builder one = plain(title, under).setLargeIcon(seen)
                .setPublicVersion(plain(name, getString(R.string.playing)).build());
        // up to Android 12 these are the buttons, after it those of the session
        if (bar) one.addAction(button("back", R.string.back, R.drawable.s_back));
        if (film)
            one.addAction(button(n.paused ? "play" : "pause", n.paused ? R.string.play : R.string.pause,
                    n.paused ? R.drawable.s_play : R.drawable.s_pause));
        if (bar) one.addAction(button("on", R.string.on, R.drawable.s_on));
        if (on && n.game) one.addAction(button("stop", R.string.quit, quit));
        if (bar) look.setShowActionsInCompactView(0, 1, 2); else if (film) look.setShowActionsInCompactView(0);
        show(one.setStyle(look).build());
    }

    private VolumeProvider loud(Now n) {
        int level = n.level < 0 ? n.most / 2 : n.level, kind = VolumeProvider.VOLUME_CONTROL_RELATIVE;
        if (Build.VERSION.SDK_INT < 30)
            return new VolumeProvider(kind, n.most, level) {
                @Override public void onAdjustVolume(int way) { turn(way); }
            };
        return new VolumeProvider(kind, n.most, level, Route.BOX) {
            @Override public void onAdjustVolume(int way) { turn(way); }
        };
    }

    /** Pulled in Android's list of places, which says every place that the finger passes, on another thread. The last one
     * counts. Louder is one step at a time, whatever was asked for: nobody wakes the house */
    static void turnTo(int level) {
        Watch one = here;
        if (one != null) one.clock.post(() -> {
            one.pull = level;
            one.clock.removeCallbacks(one.pulled);
            one.clock.postDelayed(one.pulled, 300);
        });
    }

    private void pulled() {
        if (over || now == null || now.level < 0) return;
        int far = pull - now.level, step = now.tv ? 1 : 5;
        for (int n = far > 0 ? 1 : Math.min(5, -far / step); n > 0; n--) turn(far);
    }

    private void turn(int way) { if (way != 0) press(way > 0 ? "louder" : "quieter"); }

    private Notification.Builder plain(String title, String under) {
        Notification.Builder one = new Notification.Builder(this, CHANNEL)
                .setSmallIcon(R.drawable.s_remote).setContentTitle(title).setContentText(under)
                .setContentIntent(app()).setDeleteIntent(to(GONE)).setColor(getColor(R.color.green))
                .setCategory(Notification.CATEGORY_TRANSPORT).setVisibility(Notification.VISIBILITY_PRIVATE)
                .setShowWhen(false).setOnlyAlertOnce(true).setLocalOnly(true);
        return Build.VERSION.SDK_INT >= 31
                ? one.setForegroundServiceBehavior(Notification.FOREGROUND_SERVICE_IMMEDIATE) : one;
    }

    private void show(Notification one) {
        try {
            if (Build.VERSION.SDK_INT >= 29)
                startForeground(NOTE, one, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE);
            else startForeground(NOTE, one);
        // Android does not let it begin any more
        } catch (IllegalStateException | SecurityException e) { stop(); }
    }

    private Notification.Action button(String what, int words, int sign) {
        return new Notification.Action.Builder(Icon.createWithResource(this, sign), getString(words), to(what)).build();
    }

    private PendingIntent to(String what) {
        return PendingIntent.getService(this, 0, new Intent(what, null, this, Watch.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
    }

    private PendingIntent app() {
        return PendingIntent.getActivity(this, 0,
                new Intent(this, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
                PendingIntent.FLAG_IMMUTABLE);
    }

    /** the picture of what is on, fetched once and beside: the names do not wait for it */
    private void picture() {
        if (now.kind != Now.Kind.ON || fetching) return;
        if (!cover.equals(now.picture)) { cover = now.picture; art = null; tries = 0; }
        if (art != null || cover.isEmpty() || tries > 2) return;
        tries++;
        fetching = true;
        String address = cover;
        boolean game = now.game;
        (address.startsWith("https:") ? posters : work).execute(() -> {
            Bitmap plain = line.picture(address), found = plain == null ? null : Picture.calm(plain, game);
            clock.post(() -> { fetching = false; if (address.equals(cover)) { art = found; draw(); } });
        });
    }

    private final MediaSession.Callback hands = new MediaSession.Callback() {
        @Override public void onPlay() { press("play"); }
        @Override public void onPause() { press("pause"); }
        @Override public void onSeekTo(long where) { wind(false, where); }
        @Override public void onCustomAction(String what, Bundle more) { pressed(what); }
    };
}

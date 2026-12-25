package com.carsoreo.batoceraphone;

import android.annotation.TargetApi;
import android.content.ComponentName;
import android.content.Context;
import android.content.pm.PackageManager;
import android.media.MediaRoute2Info;
import android.media.MediaRoute2ProviderService;
import android.media.MediaRouter2;
import android.media.RouteDiscoveryPreference;
import android.media.RoutingSessionInfo;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;

import java.util.Collections;
import java.util.List;

/** The box as a place that this app plays to, for Android's player: it then says the box's name instead of "Other
 * device", and Android 14 gives the volume keys only to an app that has such a place. No other app sees it. Android
 * starts and ends this service by itself, and would do so for every player on the phone: so it is switched on only while
 * Watch is. */
@TargetApi(30)
public final class Route extends MediaRoute2ProviderService {
    /** the session's name: the player's volume goes by it (Watch), and so Android knows that the two belong together */
    static final String BOX = "box";
    private static final String KIND = "com.carsoreo.batoceraphone.BOX";

    private static final int LOUD = MediaRoute2Info.PLAYBACK_VOLUME_VARIABLE;

    private static volatile Route here;
    private static volatile String name;
    private static volatile int level, most = 100;
    private static volatile boolean known;

    @Override public void onCreate() { super.onCreate(); here = this; tell(); }
    @Override public void onDestroy() { if (here == this) here = null; super.onDestroy(); }

    private static void tell() {
        Route service = here;
        if (service != null) service.notifyRoutes(name == null ? Collections.emptyList() : List.of(place(service)));
    }

    private static MediaRoute2Info place(Context c) {
        MediaRoute2Info.Builder one = new MediaRoute2Info.Builder(BOX, name).addFeature(KIND)
                .setConnectionState(MediaRoute2Info.CONNECTION_STATE_CONNECTED)
                .setVolumeHandling(LOUD).setVolumeMax(most).setVolume(level);
        if (Build.VERSION.SDK_INT >= 34)
            one.setType(MediaRoute2Info.TYPE_REMOTE_TV)
                    .setVisibilityRestricted(Collections.singleton(c.getPackageName()));
        return one.build();
    }

    @Override public void onCreateSession(long request, String who, String route, Bundle more) {
        if (!getPackageName().equals(who) || !BOX.equals(route) || name == null) {
            notifyRequestFailed(request, REASON_REJECTED);
            return;
        }
        notifySessionCreated(request, session());
    }

    private RoutingSessionInfo session() {
        return new RoutingSessionInfo.Builder(BOX, getPackageName()).setName(name).addSelectedRoute(BOX)
                .setVolumeHandling(LOUD).setVolumeMax(most).setVolume(level).build();
    }

    /** how loud it is, for that list */
    static void loud(int now, int of) {
        known = now >= 0;
        if (!known || now == level && of == most) return;
        level = now; most = of;
        Route service = here;
        if (service != null && name != null && service.getSessionInfo(BOX) != null)
            service.notifySessionUpdated(service.session());
        tell();
    }

    @Override public void onReleaseSession(long request, String session) { notifySessionReleased(session); }
    @Override public void onSelectRoute(long request, String session, String route) { refuse(request); }
    @Override public void onDeselectRoute(long request, String session, String route) { refuse(request); }
    @Override public void onTransferToRoute(long request, String session, String route) { refuse(request); }
    /** the bar in Android's list. The keys and the player do not come by here */
    @Override public void onSetRouteVolume(long request, String route, int volume) { pulled(volume); }
    @Override public void onSetSessionVolume(long request, String session, int volume) { pulled(volume); }
    private static void pulled(int volume) { if (known) Watch.turnTo(volume); }

    private void refuse(long request) { notifyRequestFailed(request, REASON_REJECTED); }

    /** is this service switched on? Off again after a Watch that Android ended in the middle, too */
    static void there(Context c, boolean on) {
        c.getPackageManager().setComponentEnabledSetting(new ComponentName(c, Route.class),
                on ? PackageManager.COMPONENT_ENABLED_STATE_ENABLED : PackageManager.COMPONENT_ENABLED_STATE_DEFAULT,
                PackageManager.DONT_KILL_APP);
    }

    /** the other side of it: this app chooses that place, and leaves it. For the main thread */
    static final class Choice extends MediaRouter2.RouteCallback {
        private final Context app;
        private final MediaRouter2 router;
        private final Handler clock = new Handler(Looper.getMainLooper());
        /** Android's list of places has "This phone" in it. Nothing plays here, so whoever taps that is back at the
         * box */
        private final MediaRouter2.TransferCallback back = new MediaRouter2.TransferCallback() {
            @Override public void onTransfer(MediaRouter2.RoutingController from, MediaRouter2.RoutingController to) {
                boolean phone = to.equals(router.getSystemController());
                look(phone);
                if (!phone) return;
                from.release();
                clock.postDelayed(Choice.this::choose, 500);
            }
            @Override public void onStop(MediaRouter2.RoutingController from) {
                clock.postDelayed(Choice.this::again, 500);
            }
        };

        Choice(Context c, String called) {
            app = c.getApplicationContext();
            name = called;
            there(app, true);
            tell();
            router = MediaRouter2.getInstance(app);
            router.registerTransferCallback(app.getMainExecutor(), back);
            look(true);
            choose();
        }

        /** From Android 16 on it looks at our place only for an app that looks around itself and is on the screen, as it
         * is when Watch begins. Not needed any more once the place is chosen */
        void look(boolean around) {
            router.registerRouteCallback(app.getMainExecutor(), this,
                    new RouteDiscoveryPreference.Builder(List.of(KIND), around).build());
        }

        @Override public void onRoutesAdded(List<MediaRoute2Info> routes) { choose(); }

        /** if somebody left the box in Android's list. From Android 16 on it works only while the app is on the screen */
        void again() {
            if (name == null || router.getControllers().size() > 1) return;
            look(true);
            choose();
        }

        private void choose() {
            if (name == null || router.getControllers().size() > 1) return;          // the first is the phone itself
            for (MediaRoute2Info one : router.getRoutes())
                if (one.getFeatures().contains(KIND)) { router.transferTo(one); return; }
        }

        void leave() {
            clock.removeCallbacksAndMessages(null);
            router.unregisterTransferCallback(back);
            router.stop();
            router.unregisterRouteCallback(this);
            name = null;
            Route service = here;
            if (service != null) service.notifySessionReleased(BOX);          // also when Android was still on its way there
            tell();
            there(app, false);
        }
    }
}

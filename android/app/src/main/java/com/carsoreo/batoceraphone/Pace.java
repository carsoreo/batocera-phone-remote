package com.carsoreo.batoceraphone;

/** When the box is asked again, and when that is over. All times in milliseconds that also count while the phone
 * sleeps. No Android in here.
 *
 * While the screen is on: every 18 seconds, every 10 when nothing is on any more, and every 2 while something is being
 * started. While it is dark: every 15 minutes, and only when the phone is awake anyway. Over: 3 minutes after the last
 * thing ended, 2 minutes without an answer, an hour of pause, 12 hours after somebody used it.
 *
 * At the end of a film it asks right then: the next episode is there in time. */
final class Pace {
    static final long END = -1, FAST = 2000, LIT = 18000, SOON = 10000, DARK = 15 * 60000, AGAIN = 1000;
    static final long FIRST = 10000, STARTS = 3 * 60000, NOTHING = 3 * 60000, SILENT = 2 * 60000, LOST = 60 * 60000,
            PAUSED = 60 * 60000, LONGEST = 12 * 3600000L, GAP = 10000;

    private long used, answered, began = -1, nothing = -1, silent = -1, paused = -1;
    private long gap = -1;
    private int ends;
    private boolean seen, wished, twice, film, bar;

    /** wished: something was just started or pressed here, so the box may need a moment until it shows */
    void use(boolean wished, long at) { used = at; this.wished |= wished; if (!seen) answered = at; }

    /** the screen goes on or off: how long it was silent in the dark says nothing */
    void light() { silent = -1; twice = false; }

    /** One question that gets lost is no news: what stands there stays until the next one, some seconds later */
    boolean isNews(Now n, long at) {
        // between two episodes nothing is on for some seconds: the player stays as it is until the next one is there
        if (n.kind != Now.Kind.NOTHING || !film) gap = -1;
        else if (gap < 0) gap = at;
        if (gap >= 0 && at - gap < GAP) return false;
        if (n.kind != Now.Kind.SILENT) film = n.kind == Now.Kind.ON && !n.game;
        return n.kind != Now.Kind.SILENT || silent >= 0;
    }

    /** To be told every answer, after isNews(). The milliseconds until the next question, or END */
    long after(Now n, boolean lit, long at) {
        if (n.kind == Now.Kind.STRANGER || at - used >= LONGEST) return END;
        boolean on = n.kind == Now.Kind.ON || n.kind == Now.Kind.STARTING;
        if (!seen && !on) return wished && at - used < FIRST ? FAST : END;
        seen = true;
        if (on) wished = false;
        if (n.kind == Now.Kind.SILENT) {
            boolean first = silent < 0;
            if (first) silent = at;
            if (!lit) return at - answered >= LOST ? END : DARK;
            return at - silent >= SILENT ? END : first ? AGAIN : LIT / 2;
        }
        answered = at; silent = -1;
        if (n.kind != Now.Kind.ON || n.length >= 0) bar = false;
        began = n.kind == Now.Kind.STARTING || n.waits ? began < 0 ? at : began : -1;
        nothing = n.kind == Now.Kind.NOTHING ? nothing < 0 ? at : nothing : -1;
        paused = n.kind == Now.Kind.ON && n.paused ? paused < 0 ? at : paused : -1;
        if (nothing >= 0 && at - nothing >= NOTHING || paused >= 0 && at - paused >= PAUSED) return END;
        if (lit && began >= 0 && at - began < STARTS || nothing >= 0 && wished && at - used < FIRST) return FAST;
        // the box has only now asked the TV whether it is on: whose volume it is, it knows in a moment
        if (lit && n.tv && n.level < 0 && !twice) { twice = true; return AGAIN; }
        if (lit && gap >= 0 && at - gap < GAP) return FAST;
        // Kodi may not know yet how long it is. A live stream never does: asked once more, and no more
        if (lit && n.kind == Now.Kind.ON && !n.game && n.length < 0 && !bar) { bar = true; return FAST; }
        if (n.length < 0 || n.length - n.at > LIT) ends = 0;
        else if (lit && !n.paused && ends++ < 5) return Math.max(FAST, n.length - n.at + 1000);
        // the next episode comes soon, if it comes
        return nothing >= 0 ? lit ? SOON : NOTHING : lit ? LIT : DARK;
    }
}

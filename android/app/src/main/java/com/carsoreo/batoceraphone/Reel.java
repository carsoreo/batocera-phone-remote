package com.carsoreo.batoceraphone;

/** Where the film is, between two answers of the box: it runs on by itself, so that nobody has to ask every second. All
 * in milliseconds; at: a time that also counts while the phone sleeps. No Android in here. */
final class Reel {
    /** an answer that is this near to what is shown changes nothing: the bar would only tremble */
    static final long NEAR = 2000;

    private long from, since, length = -1;
    private boolean runs;

    /** Winding stops this long before the end, as on the box (box.py): the end itself would end the film, and a thumb
     * that slipped there needs the time to go back */
    static long last(long length) { return Math.min(30000, length / 10); }

    /** so near to the end that nothing is left to go on to */
    boolean ends(long at) { return now(at) >= length - last(length); }

    /** is there a bar? */
    boolean bar() { return length > 0; }
    long length() { return length; }
    long now(long at) { return Math.max(0, Math.min(from + (runs ? at - since : 0), Math.max(length, 0))); }

    /** What the box said. True when what is shown has to change. anew: something else is on than before */
    boolean take(long where, long length, boolean paused, boolean anew, long at) {
        boolean near = Math.abs(now(at) - where) < NEAR, same = !anew && this.length == length && runs == !paused;
        if (same && (near || length <= 0)) return false;
        // paused or gone on: it stays where it stands, if that is about right
        from = !anew && near && this.length == length ? now(at) : where;
        since = at; runs = !paused; this.length = length;
        return true;
    }

    /** Somebody winds it: shown at once, before the box has done it. Where it goes to, never out of the film */
    long to(long where, long at) {
        from = Math.max(0, Math.min(where, Math.max(0, length - last(length))));
        since = at;
        return from;
    }

    /** some seconds on or back. Near the end, on does not go back */
    long by(long far, long at) {
        long here = now(at), end = Math.max(0, length - last(length));
        from = Math.max(0, Math.min(here + far, far > 0 ? Math.max(end, here) : end));
        since = at;
        return from;
    }
}

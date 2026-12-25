package com.carsoreo.batoceraphone;

/** Whether the pass may go to a place. Whoever answers at our box's address can be somebody else: in a stranger's
 * Wi-Fi, or at home when the box is off and another device has got its address. So it first has to show that it knows
 * the pass (Boxes.proof), in each network, and again after five minutes, after a question that failed, and whenever
 * somebody comes back to the app. No Android in here. */
final class Gate {
    /** SILENT: nobody answers. STRANGER: somebody does who does not know the pass */
    enum Answer { OPEN, SILENT, STRANGER }

    interface Proof { Boolean of(Object network, String place, String pass); }

    static final long LASTS = 5 * 60000;

    private final Proof proof;
    private Object network;
    private String place, pass;
    private long since;
    private int seen;
    /** counts up: what was shown before that does not count any more */
    private volatile int now = 1;

    Gate(Proof proof) { this.proof = proof; }

    /** Waits for the network when it has to be shown anew. One at a time: ten questions of the page at once are one
     * proof. Without a pass there is nothing to lose */
    synchronized Answer ask(Object network, String place, String pass, long at) {
        if (pass == null) return Answer.OPEN;
        int now = this.now;
        if (seen == now && at - since < LASTS && place.equals(this.place) && pass.equals(this.pass)
                && java.util.Objects.equals(network, this.network))
            return Answer.OPEN;
        seen = 0;
        Boolean knows = proof.of(network, place, pass);
        if (knows == null) return Answer.SILENT;
        if (!knows) return Answer.STRANGER;
        this.network = network; this.place = place; this.pass = pass; since = at; seen = now;
        return Answer.OPEN;
    }

    /** Does not wait, so also for the screen */
    @SuppressWarnings("NonAtomicOperationOnVolatileField")
    void shut() { now++; }
}

package com.carsoreo.batoceraphone;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.junit.Test;

public class ReelTest {
    private static final long LONG = 9000000;
    private final Reel reel = new Reel();

    @Test public void itRunsOnByItself() {
        assertTrue(reel.take(60000, LONG, false, true, 1000));
        assertEquals(78000, reel.now(19000));
        // an answer that comes a little early or late does not make the bar tremble
        assertFalse(reel.take(77000, LONG, false, false, 19000));
        assertFalse(reel.take(79500, LONG, false, false, 19000));
        assertEquals(78000, reel.now(19000));
        // somebody has wound it at the TV
        assertTrue(reel.take(300000, LONG, false, false, 20000));
        assertEquals(301000, reel.now(21000));
    }

    @Test public void aPauseStaysWhereItStands() {
        reel.take(60000, LONG, false, true, 0);
        assertTrue(reel.take(69000, LONG, true, false, 10000));
        assertEquals(70000, reel.now(10000)); assertEquals(70000, reel.now(500000));
        assertFalse(reel.take(69900, LONG, true, false, 500000));
        assertTrue(reel.take(70000, LONG, false, false, 500000));
        assertEquals(75000, reel.now(505000));
    }

    @Test public void theNextFilmBeginsAnew() {
        reel.take(60000, LONG, false, true, 0);
        assertTrue(reel.take(1000, LONG, false, true, 60000)); assertEquals(1000, reel.now(60000));
        assertTrue(reel.take(61000, 1800000, false, false, 120000));
    }

    @Test public void neverOutOfTheFilm() {
        reel.take(LONG - 4000, LONG, false, true, 0);
        assertEquals(LONG, reel.now(60000));
        assertEquals(LONG - 3000, reel.by(30000, 1000));          // the end is near: on does not go back
        assertEquals(LONG - 30000, reel.to(LONG * 2, 1000));
        assertEquals(LONG - 40000, reel.by(-10000, 1000));
        assertEquals(LONG - 30000, reel.by(30000, 1000));
        assertTrue(reel.ends(1000)); assertFalse(reel.ends(-20000));
        assertEquals(6000, Reel.last(60000));
        assertEquals(0, reel.to(-5, 1000)); assertEquals(0, reel.by(-10000, 1000));
        assertEquals(60000, reel.by(30000, 1000) + 30000);
    }

    /** three quick taps are ninety seconds */
    @Test public void tapsAddUp() {
        reel.take(0, LONG, true, true, 0);
        reel.by(30000, 0); reel.by(30000, 100);
        assertEquals(90000, reel.by(30000, 200));
    }

    @Test public void aStreamHasNoBar() {
        reel.take(0, -1, false, true, 0);
        assertFalse(reel.bar()); assertEquals(0, reel.now(5000));
        assertFalse(reel.take(0, -1, false, false, 18000));
    }
}

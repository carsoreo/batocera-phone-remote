package com.carsoreo.batoceraphone;

import static org.junit.Assert.assertEquals;

import org.junit.Test;

import java.util.Arrays;
import java.util.List;

public class GateTest {
    private int proofs;
    private Boolean knows = true;
    private final Gate gate = new Gate((network, place, pass) -> { proofs++; return knows; });

    private Gate.Answer ask(String network, String place, String pass, long at) {
        return gate.ask(network, place, pass, at);
    }

    @Test public void aProofLastsForOneNetworkOnePlaceAndOnePass() {
        for (int n = 0; n < 10; n++) assertEquals(Gate.Answer.OPEN, ask("home", "a", "p", 1000 + n));
        assertEquals(1, proofs);
        ask("cafe", "a", "p", 1100); assertEquals(2, proofs);
        ask("cafe", "b", "p", 1100); assertEquals(3, proofs);
        ask("cafe", "b", "q", 1100); assertEquals(4, proofs);
        ask(null, "b", "q", 1100); assertEquals(5, proofs);
        ask(null, "b", "q", 1100 + Gate.LASTS); assertEquals(6, proofs);
    }

    /** the same address, and somebody else behind it */
    @Test public void aStrangerGetsNothing() {
        assertEquals(Gate.Answer.OPEN, ask("home", "a", "p", 0));
        knows = false;
        assertEquals(Gate.Answer.STRANGER, ask("cafe", "a", "p", 1));
        assertEquals(Gate.Answer.STRANGER, ask("cafe", "a", "p", 2));
        knows = null;
        assertEquals(Gate.Answer.SILENT, ask("cafe", "a", "p", 3));
        knows = true;
        assertEquals(Gate.Answer.OPEN, ask("home", "a", "p", 4));
        assertEquals(5, proofs);          // what was proven at home before does not come back by itself
    }

    @Test public void shutMeansAnew() {
        ask("home", "a", "p", 0); gate.shut();
        knows = false;
        assertEquals(Gate.Answer.STRANGER, ask("home", "a", "p", 1));
    }

    /** it is shut while the proof is on its way: that one says nothing about what came after */
    @Test public void shutInBetween() {
        Gate[] one = new Gate[1];
        int[] count = {0};
        one[0] = new Gate((network, place, pass) -> { if (count[0]++ == 0) one[0].shut(); return true; });
        one[0].ask("home", "a", "p", 0); one[0].ask("home", "a", "p", 1); one[0].ask("home", "a", "p", 2);
        assertEquals(2, count[0]);
    }

    @Test public void aNewPhoneHasNothingToLose() {
        knows = false;
        assertEquals(Gate.Answer.OPEN, ask("home", "a", null, 0));
        assertEquals(0, proofs);
    }

    /** the number of a box is no secret: a second one that says it does not take its place */
    @Test public void twoThatSayTheSame() {
        Boxes.Box real = new Boxes.Box("192.0.2.5:8096", "aaaa", "Living room"),
                wrong = new Boxes.Box("192.0.2.9:8096", "aaaa", "Living room"),
                named = new Boxes.Box("192.0.2.7:8096", "bbbb", "Living room"),
                other = new Boxes.Box("192.0.2.8:8096", "cccc", "Attic"),
                old = new Boxes.Box("192.0.2.4:8096", null, null);
        assertEquals("Living room", Boxes.label(real, List.of(real, other, old)));
        assertEquals("Living room\n192.0.2.5:8096", Boxes.label(real, List.of(wrong, real, other)));
        assertEquals("Living room\n192.0.2.9:8096", Boxes.label(wrong, List.of(wrong, real, other)));
        assertEquals("Living room\n192.0.2.7:8096", Boxes.label(named, Arrays.asList(real, named)));
        assertEquals("Attic", Boxes.label(other, List.of(wrong, real, other)));
        assertEquals("192.0.2.4:8096", Boxes.label(old, List.of(old, real)));
    }
}

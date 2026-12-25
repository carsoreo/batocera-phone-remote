package com.carsoreo.batoceraphone;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertSame;
import static org.junit.Assert.assertTrue;
import static org.junit.Assert.fail;

import org.json.JSONException;
import org.json.JSONObject;
import org.junit.Test;

public class NowTest {
    private static Now of(String said) { return of(said, false); }
    private static Now of(String said, boolean boxLoud) {
        try {
            return Now.of(new JSONObject(said.replace('\'', '"')), boxLoud);
        } catch (JSONException e) { throw new AssertionError(e); }
    }

    @Test public void aFilm() {
        Now n = of("{'now':{'place':'kodi','name':'The Bear  S2 E3','key':'film:The Bear  S2 E3','paused':true}"
                + ",'job':null,'picture':'https://image.tmdb.org/t/p/w342/p.jpg','loud':'tv','level':12,'most':60}");
        assertSame(Now.Kind.ON, n.kind);
        assertEquals("The Bear S2 E3", n.name);
        assertEquals("film:The Bear  S2 E3", n.key);          // as the box said it, or it would not stop it
        assertTrue(n.paused && n.tv && !n.game);
        assertEquals(12, n.level); assertEquals(60, n.most);
    }

    @Test public void aGame() {
        Now n = of("{'now':{'place':'game','name':'Tetris','key':'game:/r/Tetris.gb','paused':false}"
                + ",'job':{'name':'x','text':'On the TV','state':'done','age':4}"
                + ",'picture':'','loud':'box','level':null,'most':100}");
        assertSame(Now.Kind.ON, n.kind);
        assertTrue(n.game && !n.tv);
        assertEquals(-1, n.level);
    }

    @Test public void onItsWay() {
        Now n = of("{'now':{'place':'menu','name':'','key':'','paused':false}"
                + ",'job':{'name':'Dune','text':'Opening Kodi','state':'working','age':1}"
                + ",'picture':'','loud':'box','level':null,'most':100}");
        assertSame(Now.Kind.STARTING, n.kind);
        assertEquals("Dune", n.name); assertEquals("Opening Kodi", n.says);
    }

    @Test public void nothing() {
        for (String job : new String[]{"null", "{'name':'Dune','text':'Waiting','state':'waiting','age':1}",
                "{'name':'Dune','text':'No','state':'failed','age':1}"})
            assertSame(Now.Kind.NOTHING,
                    of("{'now':{'place':'menu','name':'','key':'','paused':false},'job':" + job
                    + ",'picture':'','loud':'box','level':null,'most':100}").kind);
    }

    /** a box from before /api/on: the page's rule for whose volume it is */
    @Test public void anOlderBox() {
        String film =
                "{'now':{'place':'kodi','name':'Dune','key':'film:Dune','paused':false},'job':null,'films':true"
                + ",'tv':{'paired':%s,'there':%s,'on':%s,'volume':9,'most':100}}";
        assertTrue(of(String.format(film, true, true, true)).tv);
        assertEquals(9, of(String.format(film, true, true, true)).level);
        // a line that is gone for a second says nothing
        assertTrue(of(String.format(film, true, false, false)).tv);
        assertFalse(of(String.format(film, true, true, false)).tv);
        assertFalse(of(String.format(film, false, false, false)).tv);
        assertFalse(of(String.format(film, true, true, true), true).tv);
        assertEquals("", of(String.format(film, true, true, true)).picture);
        assertFalse(of("{'now':{'place':'game','name':'x','key':'game:x','paused':false},'job':null}").tv);
    }

    @Test public void nonsense() {
        for (String said : new String[]{"{}", "{'now':3}", "[]"})
            try {
                Now.of(new JSONObject(said.replace('\'', '"')), false);
                fail(said);
            } catch (JSONException e) { /* no answer, then */ }
        assertEquals(120, of("{'now':{'place':'kodi','name':'" + "x".repeat(500)
                + "','key':'k'},'job':null,'loud':'box','most':0,'level':900}").name.length());
    }

    @Test public void anEpisodeWithItsBar() {
        String now = "{'now':{'place':'kodi','name':'The Bear  S2 E3','key':'k','paused':false},'job':null,'picture':'p','wide':'w','loud':'box','film':%s}";
        Now n = of(String.format(now, "{'title':'Pasta','under':'The Bear \u00b7 S2 E3','at':61.5,'length':1800,'seek':true}"));
        assertEquals("Pasta", n.title); assertEquals("The Bear \u00b7 S2 E3", n.under); assertEquals("w", n.picture);
        assertEquals(61500, n.at); assertEquals(1800000, n.length);
        // a stream without an end, and an answer that makes no sense
        for (String film : new String[]{"{'title':'News','at':0,'length':null,'seek':false}", "{'title':'News','at':-4,'length':10,'seek':true}", "{'title':'News','length':0,'seek':true}"}) {
            assertEquals(-1, of(String.format(now, film)).length);
            assertEquals("News", of(String.format(now, film)).title);
        }
        assertEquals("The Bear S2 E3", of(String.format(now, "null")).title);
    }

    @Test public void aGamesConsole() {
        Now n = of("{'now':{'place':'game','name':'Tetris','key':'game:/t','paused':false},'job':null,'picture':'p','wide':'','loud':'box','under':'Game Boy'}");
        assertEquals("Tetris", n.title); assertEquals("Game Boy", n.under); assertEquals("p", n.picture); assertEquals(-1, n.length);
    }
}

package com.carsoreo.batoceraphone;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;

import org.json.JSONException;
import org.json.JSONObject;
import org.junit.Test;

public class PaceTest {
    private static final long MINUTE = 60000, HOUR = 60 * MINUTE;
    private static final Now FILM = now("kodi", "film:Dune", false, false),
            PAUSED = now("kodi", "film:Dune", true, false), GAME = now("game", "game:/t", false, false),
            NOTHING = now("menu", "", false, false), STARTING = now("menu", "", false, true);

    private static Now now(String place, String key, boolean paused, boolean works) {
        try {
            JSONObject on = new JSONObject().put("place", place).put("name", "x").put("key", key).put("paused", paused);
            Object job = JSONObject.NULL;
            if (works) job = new JSONObject().put("name", "x").put("text", "y").put("state", "working");
            return Now.of(new JSONObject().put("now", on).put("job", job).put("loud", "box")
                    .put("film", place.equals("kodi") ? new JSONObject().put("at", 5).put("length", 9000).put("seek", true) : JSONObject.NULL), false);
        } catch (JSONException e) { throw new AssertionError(e); }
    }

    /** how many questions there are and when it ends, when the box says the same all the time after something was on */
    private static long[] run(Now first, Now then, boolean lit, long until) {
        Pace pace = new Pace();
        pace.use(true, 0);
        long at = 0, asked = 1, wait;
        pace.isNews(first, 0);
        at += pace.after(first, lit, 0);
        while (at < until) {
            asked++;
            pace.isNews(then, at);
            wait = pace.after(then, lit, at);
            if (wait == Pace.END) return new long[]{asked, at};
            assertTrue(wait > 0);
            at += wait;
        }
        return new long[]{asked, -1};
    }

    @Test public void questionsInAnHour() {
        assertEquals(200, run(FILM, FILM, true, HOUR)[0]);
        assertEquals(200, run(GAME, GAME, true, HOUR)[0]);
        assertEquals(4, run(FILM, FILM, false, HOUR)[0]);
        assertEquals(4, run(GAME, GAME, false, HOUR)[0]);
    }

    @Test public void itEndsByItself() {
        assertEquals(3 * MINUTE + Pace.LIT, run(FILM, NOTHING, true, HOUR)[1]);
        assertEquals(24, run(FILM, NOTHING, true, HOUR)[0]);
        assertEquals(Pace.DARK + 3 * MINUTE, run(FILM, NOTHING, false, HOUR)[1]);
        assertTrue(run(FILM, Now.SILENT, true, HOUR)[1] <= Pace.LIT + 2 * MINUTE + 15000);
        assertTrue(run(FILM, Now.SILENT, true, HOUR)[0] <= 18);
        assertEquals(Pace.DARK, run(FILM, Now.STRANGER, false, HOUR)[1]);
        assertTrue(run(PAUSED, PAUSED, true, 3 * HOUR)[1] == HOUR);
        assertEquals(12 * HOUR, run(GAME, GAME, true, 20 * HOUR)[1]);
        assertEquals(12 * HOUR, run(GAME, GAME, false, 20 * HOUR)[1]);
    }

    /** a phone that sleeps without its Wi-Fi: it is still there when somebody takes it up, but not for ever */
    @Test public void silentInTheDark() {
        assertEquals(HOUR, run(FILM, Now.SILENT, false, 5 * HOUR)[1]);
        Pace pace = new Pace();
        pace.use(true, 0); pace.after(FILM, false, 0); pace.after(Now.SILENT, false, 15 * MINUTE); pace.light();
        assertFalse(pace.isNews(Now.SILENT, 0));
        assertEquals(Pace.AGAIN, pace.after(Now.SILENT, true, 40 * MINUTE));
        assertTrue(pace.isNews(Now.SILENT, 0));
        assertEquals(Pace.LIT, pace.after(FILM, true, 40 * MINUTE + 3000));
    }

    @Test public void oneLostQuestionIsNoNews() {
        Pace pace = new Pace();
        pace.use(false, 0); pace.after(FILM, true, 0);
        assertFalse(pace.isNews(Now.SILENT, 0));
        assertEquals(Pace.AGAIN, pace.after(Now.SILENT, true, 30000));
        assertTrue(pace.isNews(FILM, 0));
        assertEquals(Pace.LIT, pace.after(FILM, true, 33000));
        assertFalse(pace.isNews(Now.SILENT, 0));
    }

    /** the app was left while nothing was on: nothing is shown. After Play the box gets some seconds */
    @Test public void whetherItBeginsAtAll() {
        Pace left = new Pace(); left.use(false, 0);
        assertEquals(Pace.END, left.after(NOTHING, true, 100));
        Pace silent = new Pace(); silent.use(false, 0);
        assertEquals(Pace.END, silent.after(Now.SILENT, true, 2500));
        Pace pressed = new Pace(); pressed.use(true, 0);
        assertEquals(Pace.FAST, pressed.after(NOTHING, true, 100));
        assertEquals(Pace.FAST, pressed.after(STARTING, true, 2100));
        assertEquals(Pace.LIT, pressed.after(FILM, true, 30000));
        Pace volume = new Pace(); volume.use(true, 0); volume.use(false, 500);
        assertEquals(Pace.FAST, volume.after(NOTHING, true, 600));
        assertEquals(Pace.END, volume.after(NOTHING, true, 10600));
    }

    /** nobody sees it, and the phone could not sleep */
    @Test public void aStartInTheDark() { assertTrue(run(STARTING, STARTING, false, HOUR)[0] <= 5); }

    /** something new after the last thing ended: the question can be quicker than the start */
    @Test public void theNextThing() {
        Pace pace = new Pace();
        pace.use(true, 0); pace.after(FILM, true, 0); pace.after(NOTHING, true, 30000);
        assertEquals(Pace.SOON, pace.after(NOTHING, true, 60000));
        pace.use(true, 80000);
        assertEquals(Pace.FAST, pace.after(NOTHING, true, 80100));
        assertEquals(Pace.FAST, pace.after(STARTING, true, 82100));
        assertEquals(Pace.SOON, pace.after(NOTHING, true, 84100));
    }

    /** the box asks the TV only once it is asked itself */
    @Test public void whoseVolumeItIs() throws JSONException {
        Now unknown = Now.of(
                new JSONObject("{\"now\":{\"place\":\"kodi\",\"key\":\"k\"},\"loud\":\"tv\",\"level\":null,\"film\":{\"at\":5,\"length\":9000,\"seek\":true}}"), false);
        Pace pace = new Pace();
        pace.use(true, 0);
        assertEquals(Pace.AGAIN, pace.after(unknown, true, 0));
        assertEquals(Pace.LIT, pace.after(unknown, true, 3000));
        pace.light();
        assertEquals(Pace.DARK, pace.after(unknown, false, 40000));
    }

    /** a start that hangs is not asked after every two seconds for ever */
    @Test public void aStartThatHangs() { assertTrue(run(STARTING, STARTING, true, HOUR)[0] < 290); }

    /** between two episodes: the player stays as it is for some seconds, and the box is asked quickly */
    @Test public void theNextEpisode() {
        Pace pace = new Pace();
        pace.use(true, 0); assertTrue(pace.isNews(FILM, 0)); pace.after(FILM, true, 0);
        assertFalse(pace.isNews(NOTHING, 18000));
        assertEquals(Pace.FAST, pace.after(NOTHING, true, 18000));
        assertFalse(pace.isNews(NOTHING, 20000));
        assertTrue(pace.isNews(FILM, 22000)); pace.after(FILM, true, 22000);
        assertFalse(pace.isNews(NOTHING, 40000)); pace.after(NOTHING, true, 40000);
        assertTrue(pace.isNews(NOTHING, 40000 + Pace.GAP));
        assertEquals(Pace.SOON, pace.after(NOTHING, true, 40000 + Pace.GAP));
        // a game that is over is over
        Pace game = new Pace();
        game.use(true, 0); game.isNews(GAME, 0); game.after(GAME, true, 0);
        assertTrue(game.isNews(NOTHING, 18000));
    }

    @Test public void atTheEndOfAFilm() throws JSONException {
        JSONObject said = new JSONObject("{\"now\":{\"place\":\"kodi\",\"key\":\"k\"},\"loud\":\"box\",\"film\":{\"at\":95,\"length\":100,\"seek\":true}}");
        Pace pace = new Pace();
        pace.use(true, 0);
        assertEquals(6000, pace.after(Now.of(said, false), true, 0));
        // a stream that is longer than it says is not asked after every two seconds for ever
        said.getJSONObject("film").put("at", 99.9);
        for (int n = 0; n < 4; n++) assertEquals(Pace.FAST, pace.after(Now.of(said, false), true, 6000));
        assertEquals(Pace.LIT, pace.after(Now.of(said, false), true, 8000));
        said.getJSONObject("film").put("at", 10);
        assertEquals(Pace.LIT, pace.after(Now.of(said, false), true, 9000));
    }

    /** Kodi may not know yet how long it is; a live stream never does */
    @Test public void noLengthYet() throws JSONException {
        Now live = Now.of(new JSONObject("{\"now\":{\"place\":\"kodi\",\"key\":\"k\"},\"loud\":\"box\",\"film\":{\"title\":\"News\",\"length\":null}}"), false);
        Pace pace = new Pace();
        pace.use(true, 0);
        assertEquals(Pace.FAST, pace.after(live, true, 0));
        assertEquals(Pace.LIT, pace.after(live, true, 2000));
        assertEquals(Pace.LIT, pace.after(live, true, 20000));
    }
}

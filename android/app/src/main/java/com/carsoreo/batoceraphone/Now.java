package com.carsoreo.batoceraphone;

import org.json.JSONException;
import org.json.JSONObject;

/** What the box said is on. No Android in here. */
final class Now {
    /** SILENT: no answer, or not at home. STRANGER: this phone is not let in, or that is not our box */
    enum Kind { ON, STARTING, NOTHING, SILENT, STRANGER }

    static final Now SILENT = new Now(Kind.SILENT), STRANGER = new Now(Kind.STRANGER);

    final Kind kind;
    /** key: what is on, as the box calls it, for stopping that and nothing else. says: how far a start or a stop is, in
     * the phone's language */
    final String key, name, says, picture;
    /** the title, and what stands under it: an episode's show and number, a game's console; "" when there is nothing */
    final String title, under;
    /** where the film is and how long it is, in milliseconds; length is -1 when it has none, and cannot be wound */
    final long at, length;
    /** tv: the buttons move the TV's volume, else the box's */
    final boolean game, paused, tv;
    /** the picture stands until enough of the film has come */
    final boolean waits;
    /** did the box say how far the film is? One slow answer of Kodi's, and it does not */
    final boolean told;
    /** how loud, of most; -1 when nobody says */
    final int level, most;

    private Now(Kind kind) { this(kind, "", "", "", "", "", "", false, false, false, -1, 100, 0, -1, false,
            false); }

    private Now(Kind kind, String key, String name, String says, String picture, String title, String under,
            boolean game, boolean paused, boolean tv, int level, int most, long at, long length,
            boolean waits, boolean told) {
        this.waits = waits; this.told = told;
        this.title = title; this.under = under; this.at = at; this.length = length;
        this.kind = kind; this.key = key; this.name = name; this.says = says; this.picture = picture;
        this.game = game; this.paused = paused; this.tv = tv; this.level = level; this.most = most;
    }

    /** The answer to /api/on, or to /api/state of a box from before that. boxLoud: that one's owner wants the box's
     * volume and never the TV's */
    static Now of(JSONObject said, boolean boxLoud) throws JSONException {
        JSONObject on = said.getJSONObject("now"), job = said.optJSONObject("job"), its = said.optJSONObject("tv");
        String key = on.optString("key"), place = on.optString("place");
        boolean works = job != null && "working".equals(job.optString("state")), knows = said.has("loud");
        boolean tv = knows ? "tv".equals(said.optString("loud"))
                : !boxLoud && its != null && its.optBoolean("paired")
                && (its.optBoolean("on") || !its.optBoolean("there"));
        int most = knows ? said.optInt("most", 100) : tv ? its.optInt("most", 100) : 100,
                level = knows ? said.optInt("level", -1) : tv ? its.optInt("volume", -1) : -1;
        if (most < 1) most = 100;
        // a box from before app 1.5 does not say how far it is, nor how an episode is called
        JSONObject film = said.optJSONObject("film");
        double at = film == null ? 0 : film.optDouble("at", 0), length = film == null ? 0 : film.optDouble("length", 0);
        boolean bar = film != null && film.optBoolean("seek") && length > 0 && at >= 0;
        String name = tidy(works ? job.optString("name") : on.optString("name")),
                title = works || film == null ? "" : tidy(film.optString("title")),
                under = works ? "" : tidy((film == null ? said : film).optString("under")),
                wide = works ? "" : said.optString("wide");
        return new Now(works ? Kind.STARTING : key.isEmpty() ? Kind.NOTHING : Kind.ON, key,
                name, works ? tidy(job.optString("text")) : "", wide.isEmpty() ? said.optString("picture") : wide,
                title.isEmpty() ? name : title, under, "game".equals(place), on.optBoolean("paused"), tv,
                Math.min(level, most), most, bar ? Math.round(at * 1000) : 0, bar ? Math.round(length * 1000) : -1,
                film != null && film.optBoolean("waits") && !on.optBoolean("paused"), film != null);
    }

    private static String tidy(String text) {
        String t = text.replaceAll("\\s+", " ").trim();
        return t.length() > 120 ? t.substring(0, 120) : t;
    }
}

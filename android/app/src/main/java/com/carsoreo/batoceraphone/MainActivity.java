package com.carsoreo.batoceraphone;

import android.Manifest;
import android.annotation.SuppressLint;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.Notification;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.PackageManager;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.graphics.Typeface;
import android.graphics.drawable.Icon;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.InputType;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.webkit.CookieManager;
import android.webkit.JsResult;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import org.json.JSONObject;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import java.util.Objects;

/** The box's own page as an app. It shows the one box that was chosen and nothing else; everything it can do is in
 * the page. */
public class MainActivity extends Activity {
    /** Away from home nothing refuses the call, it only stays silent. */
    private static final int PATIENCE = 8000;
    /** At home the page is there before this, and no wheel is seen. */
    private static final int SLOW = 600;

    private final Handler clock = new Handler(Looper.getMainLooper());
    private final Runnable late = this::away, slow = () -> this.wheel.setVisibility(View.VISIBLE);
    private WebView page;
    private View notThere, wheel, cover, find, looking;
    private LinearLayout boxes;
    private TextView nothing, again, hint;
    private EditText typed;
    private Boxes.Search search;
    private final Map<Boxes.Box, TextView> offered = new LinkedHashMap<>();
    private SharedPreferences notes;
    private boolean failed, shown, came, seek;
    private final Gate gate = new Gate((network, there, pass) -> Boxes.proof((Network) network, there, pass));
    /** where our box is, "192.0.2.7:8096"; null until one was chosen */
    private volatile String place;

    @SuppressLint("SetJavaScriptEnabled")
    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        if (Build.VERSION.SDK_INT >= 30 && !Watch.runs()) Route.there(this, false);
        notes = getSharedPreferences("box", MODE_PRIVATE);
        place = notes.getString("place", null);
        if (place == null && (place = Boxes.fromBefore(this)) != null) notes.edit().putString("place", place).apply();
        FrameLayout all = new FrameLayout(this);
        CookieManager.getInstance();
        // while the browser starts, which takes longer: nobody waits for it
        if (place != null) new Thread(this::may).start();
        page = new WebView(this);
        page.setBackgroundColor(getColor(R.color.page));
        page.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings rules = page.getSettings();
        rules.setJavaScriptEnabled(true);
        rules.setAllowFileAccess(false);
        rules.setAllowContentAccess(false);
        rules.setTextZoom(100);
        page.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest wish) {
                if (CONTROLS.equals(wish.getUrl().toString())) controls(!Watch.wanted(MainActivity.this));
                return !ours(wish.getUrl());
            }
            @Override public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest wish) {
                Uri from = wish.getUrl();
                if ("POST".equals(wish.getMethod()) && ours(from) && from.getPath() != null
                        && from.getPath().matches("/api/(start|control|key)"))
                    runOnUiThread(() -> used(from.getPath().endsWith("start")));
                if ("https".equals(from.getScheme())) return null;
                if (!ours(from)) return answer(403, "");
                // everything that goes to the box comes by here, and the browser puts the pass on it
                Gate.Answer may = may();
                if (may == Gate.Answer.OPEN) return null;
                String there = from.getAuthority();
                runOnUiThread(() -> {
                    if (!isDestroyed() && there.equals(place) && !failed) {
                        if (may == Gate.Answer.STRANGER) stranger(); else if (wish.isForMainFrame()) away();
                    }
                });
                return answer(503, getString(R.string.silent));
            }
            @Override public void onPageCommitVisible(WebView v, String url) { look(); }
            @Override public void onPageFinished(WebView v, String url) { look(); }
            @Override public void onReceivedError(WebView v, WebResourceRequest wish, WebResourceError e) {
                if (ours(wish.getUrl())) gate.shut();
                if (wish.isForMainFrame()) away();
            }
        });
        page.setWebChromeClient(new WebChromeClient() {
            @Override public boolean onJsConfirm(WebView v, String url, String question, JsResult answer) {
                new AlertDialog.Builder(MainActivity.this).setMessage(question)
                        .setPositiveButton(android.R.string.ok, (d, w) -> answer.confirm())
                        .setNegativeButton(android.R.string.cancel, (d, w) -> answer.cancel())
                        .setOnCancelListener(d -> answer.cancel()).show();
                return true;
            }
        });
        notThere = notThere();
        find = find();
        wheel = new ProgressBar(this);
        wheel.setVisibility(View.GONE);
        cover = new View(this);
        cover.setBackgroundColor(getColor(R.color.page));
        all.addView(page);
        all.addView(cover);
        all.addView(notThere);
        all.addView(find);
        all.addView(wheel, new FrameLayout.LayoutParams(px(40), px(40), Gravity.CENTER));
        setContentView(all);
        shortcut();
        if (place == null || FIND.equals(getIntent().getAction())) choices(); else open();
        if (place != null && getIntent().hasCategory(Notification.INTENT_CATEGORY_NOTIFICATION_PREFERENCES)) ask();
    }

    /** Does our box answer there, in this network? Waits for it, not for the screen */
    private Gate.Answer may() {
        String there = place;
        return there == null ? Gate.Answer.SILENT
                : gate.ask(getSystemService(ConnectivityManager.class).getActiveNetwork(), there, pass(),
                        SystemClock.elapsedRealtime());
    }

    /** what the page reads instead of the box's answer */
    private static WebResourceResponse answer(int status, String error) {
        return new WebResourceResponse("application/json", "utf-8", status, "No", Collections.emptyMap(),
                new ByteArrayInputStream(
                        ("{\"error\": " + JSONObject.quote(error) + "}").getBytes(StandardCharsets.UTF_8)));
    }

    private boolean ours(Uri to) {
        return place != null && "http".equals(to.getScheme()) && place.equals(to.getAuthority());
    }

    private void open() {
        failed = false;
        hush();
        find.setVisibility(View.GONE);
        notThere.setVisibility(View.GONE);
        cover.setVisibility(View.VISIBLE);
        page.setVisibility(View.VISIBLE);
        quiet();
        clock.postDelayed(slow, SLOW);
        // from here: WebView says that a page has started only once something answers
        clock.postDelayed(late, PATIENCE);
        page.loadUrl("http://" + place + "/");
    }

    private int px(int dp) { return Math.round(dp * getResources().getDisplayMetrics().density); }

    /** no more waiting for the page */
    private void quiet() {
        clock.removeCallbacks(late);
        clock.removeCallbacks(slow);
        wheel.setVisibility(View.GONE);
    }

    /** Is it the page? Chromium's own error page is reported under our address too, and may be the one of the try
     * before. */
    private void look() {
        if (!failed)
            page.evaluateJavascript("location.protocol", said -> { if (!failed && "\"http:\"".equals(said)) there(); });
    }

    private void there() {
        quiet();
        cover.setVisibility(View.GONE);
        row();
        String here = place, pass = pass(), id = notes.getString("id", null);
        new Thread(() -> {
            Boxes.Box box = Boxes.at(here);
            if (box != null && box.id != null && box.id.equals(id) && box.name != null)
                notes.edit().putString("name", box.name).apply();
            if (box == null || box.id == null || box.id.equals(id)) return;
            boolean ours = id == null || pass != null && Boxes.knows(here, pass);
            runOnUiThread(() -> {
                if (isDestroyed() || !here.equals(place)) return;
                if (ours) notes.edit().putString("id", box.id).putString("name", box.name).apply();
                // another box has the address now: ours may have a new one
                else if (find.getVisibility() != View.VISIBLE) follow();
            });
        }).start();
    }

    private void away() {
        failed = true;
        quiet();
        page.stopLoading();
        page.setVisibility(View.GONE);
        notThere.setVisibility(View.VISIBLE);
        follow();
    }

    // ---- our box, at another address

    /** Somebody else has our box's address, or our box does not know this phone any more. Our box may have another
     * address now: it is taken as soon as it is found */
    private void stranger() {
        choices();
        seek = true;
        hint.setText(R.string.stranger);
    }

    /** the pass that our box gave us, or null */
    private String pass() {
        return Boxes.pass(CookieManager.getInstance(), place);
    }

    /** It does not answer. A router may have given it another address: it is looked for, and gets its pass there once
     * it has shown that it knows it */
    private void follow() {
        String id = notes.getString("id", null), pass = pass(), before = place;
        if (id == null || pass == null) return;
        hush();
        search = new Boxes.Search(this, getString(R.string.also), box -> {
            if (!id.equals(box.id) || box.place.equals(before)) return;
            new Thread(() -> {
                if (Boxes.knows(box.place, pass))
                    runOnUiThread(() -> {
                        if (!isDestroyed() && before.equals(place) && find.getVisibility() != View.VISIBLE)
                            move(box, pass);
                    });
            }).start();
        }, () -> { });
    }

    private void move(Boxes.Box box, String pass) {
        CookieManager cookies = CookieManager.getInstance();
        cookies.setCookie("http://" + place + "/", Boxes.COOKIE + "=; Max-Age=0; Path=/");
        choose(box);
        cookies.setCookie("http://" + place + "/",
                Boxes.COOKIE + "=" + pass + "; Max-Age=31536000; Path=/; HttpOnly; SameSite=Strict", done -> open());
    }

    /** The one that somebody chose. When it is our box at another address, it gets its pass there, too */
    private void take(Boxes.Box box) {
        // it cannot show that it knows a pass, and would get none
        if (box.id == null) { nothing.setText(R.string.old_box); return; }
        String before = place, pass = before == null ? null : pass();
        boolean moved = pass != null && box.id.equals(notes.getString("id", null)) && !box.place.equals(before);
        String old = Boxes.pass(CookieManager.getInstance(), box.place);
        new Thread(() -> {
            boolean ours = moved && Boxes.knows(box.place, pass),
                    wrong = old != null && Boolean.FALSE.equals(Boxes.proof(null, box.place, old));
            runOnUiThread(() -> {
                if (isDestroyed() || !Objects.equals(before, place)) return;
                if (ours) { move(box, pass); return; }
                choose(box);
                // somebody chose this one all the same: it gets no old pass, and gives a new one for a code
                if (wrong)
                    CookieManager.getInstance()
                            .setCookie("http://" + place + "/", Boxes.COOKIE + "=; Max-Age=0; Path=/", done -> open());
                else open();
            });
        }).start();
    }

    private void choose(Boxes.Box box) {
        place = box.place;
        notes.edit().putString("place", box.place).putString("id", box.id).putString("name", box.name).apply();
        Watch.end();                                // it asks the box from before
    }

    // ---- which box

    private static final String FIND = "com.carsoreo.batoceraphone.FIND";

    /** a long press on the app's sign: another box, also while this one answers */
    private void shortcut() {
        ShortcutManager signs = getSystemService(ShortcutManager.class);
        if (signs != null)
            signs.setDynamicShortcuts(Collections.singletonList(new ShortcutInfo.Builder(this, "another")
                    .setShortLabel(getString(R.string.another))
                    .setIcon(Icon.createWithResource(this, R.mipmap.ic_launcher))
                    .setIntent(new Intent(FIND, null, this, MainActivity.class)).build()));
    }

    private void hush() {
        if (search != null) search.stop();
        search = null;
    }

    private void choices() {
        hush();
        failed = true;                              // the page is not wanted any more, should it still come
        quiet();
        page.stopLoading();
        page.setVisibility(View.GONE);
        notThere.setVisibility(View.GONE);
        find.setVisibility(View.VISIBLE);
        seek = false;
        hint.setText(R.string.home_only);
        boxes.removeAllViews();
        offered.clear();
        nothing.setText("");
        again.setVisibility(View.INVISIBLE);
        looking.setVisibility(View.VISIBLE);
        search = new Boxes.Search(this, getString(R.string.also), this::offer, () -> {
            looking.setVisibility(View.INVISIBLE);
            again.setVisibility(View.VISIBLE);
            if (boxes.getChildCount() == 0) nothing.setText(R.string.none);
        });
    }

    private void offer(Boxes.Box box) {
        String pass = place == null ? null : pass(), before = place;
        if (seek && pass != null && box.id != null && box.id.equals(notes.getString("id", null))
                && !box.place.equals(before))
            new Thread(() -> {
                if (Boxes.knows(box.place, pass))
                    runOnUiThread(() -> { if (!isDestroyed() && seek && before.equals(place)) move(box, pass); });
            }).start();
        TextView one = button("", R.drawable.row, v -> take(box));
        one.setSingleLine(false);
        one.setMaxLines(2);
        one.setMinHeight(px(54));
        one.setContentDescription((box.name == null ? "" : box.name + ", ") + box.place);
        LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(px(300), LinearLayout.LayoutParams.WRAP_CONTENT);
        at.topMargin = px(8);
        boxes.addView(one, at);
        offered.put(box, one);
        offered.forEach((each, its) -> its.setText(Boxes.label(each, offered.keySet())));
    }

    /** what was typed */
    private void go() {
        String words = typed.getText().toString();
        if (words.trim().isEmpty()) return;
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(typed.getWindowToken(), 0);
        nothing.setText("");
        looking.setVisibility(View.VISIBLE);
        new Thread(() -> {
            String there = Boxes.place(words);
            Boxes.Box box = there == null ? null : Boxes.at(there);
            runOnUiThread(() -> {
                if (isDestroyed() || find.getVisibility() != View.VISIBLE) return;
                if (box != null) { take(box); return; }
                // else it is still looking around
                if (again.getVisibility() == View.VISIBLE) looking.setVisibility(View.INVISIBLE);
                nothing.setText(there == null ? R.string.not_home : R.string.nobody);
            });
        }).start();
    }

    private TextView button(String words, int ground, View.OnClickListener act) {
        TextView b = text(new Button(this), words, 17, ground == 0 ? R.color.dim : R.color.text);
        // the quiet ones look as they do on the page
        b.setTypeface(ground == 0 ? Typeface.DEFAULT : Typeface.DEFAULT_BOLD);
        b.setAllCaps(false);
        b.setStateListAnimator(null);
        b.setSingleLine();
        b.setEllipsize(android.text.TextUtils.TruncateAt.END);
        b.setBackgroundResource(ground == 0 ? R.drawable.quiet : ground);
        b.setOnClickListener(act);
        return b;
    }

    private View find() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER_HORIZONTAL);
        box.setPadding(px(16), px(72), px(16), px(24));
        TextView title = text(new TextView(this), getString(R.string.which), 20, R.color.text);
        title.setTypeface(Typeface.DEFAULT_BOLD);
        hint = text(new TextView(this), getString(R.string.home_only), 17, R.color.dim);
        hint.setPadding(0, px(6), 0, px(12));
        boxes = new LinearLayout(this);
        boxes.setOrientation(LinearLayout.VERTICAL);
        boxes.setGravity(Gravity.CENTER_HORIZONTAL);
        boxes.setMinimumHeight(px(70));
        nothing = text(new TextView(this), "", 17, R.color.dim);
        looking = new ProgressBar(this);
        FrameLayout news = new FrameLayout(this);
        news.addView(nothing, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.WRAP_CONTENT, Gravity.CENTER));
        news.addView(looking, new FrameLayout.LayoutParams(px(28), px(28), Gravity.CENTER));
        typed = new EditText(this);
        text(typed, "", 17, R.color.text);
        typed.setHint(R.string.address);
        typed.setHintTextColor(getColor(R.color.dim));
        typed.setSingleLine();
        typed.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        typed.setImeOptions(EditorInfo.IME_ACTION_GO);
        // not a button: it has a rim, and what is typed begins on the left
        typed.setBackgroundResource(R.drawable.field);
        typed.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        typed.setPadding(px(16), 0, px(16), 0);
        typed.setOnEditorActionListener((v, what, key) -> { go(); return true; });
        again = button(getString(R.string.search), 0, v -> choices());
        box.addView(title);
        box.addView(hint);
        box.addView(boxes);
        box.addView(news, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, px(56)));
        box.addView(typed, new LinearLayout.LayoutParams(px(300), px(54)));
        LinearLayout.LayoutParams under = new LinearLayout.LayoutParams(px(300), px(54));
        under.topMargin = px(8);
        box.addView(button(getString(R.string.connect), R.drawable.go, v -> go()), under);
        box.addView(again, new LinearLayout.LayoutParams(px(300), px(54)));
        ScrollView all = new ScrollView(this);
        all.setFillViewport(true);
        all.addView(box);
        all.setVisibility(View.GONE);
        return all;
    }

    @Override protected void onNewIntent(Intent why) {
        super.onNewIntent(why);
        if (FIND.equals(why.getAction())) choices();
        if (why.hasCategory(Notification.INTENT_CATEGORY_NOTIFICATION_PREFERENCES)) ask();
    }

    // ---- the controls on the lock screen

    private static final String CONTROLS = "batoceraphone:controls";
    private static final int MAY = 1;
    private long told;

    /** Something was started or pressed on the page. The first time something was started, it is asked whether the lock
     * screen should have the controls too: once, and never again */
    private void used(boolean started) {
        long at = SystemClock.elapsedRealtime();
        if (!started && at - told < 5000) return;          // a volume key that is held
        told = at;
        Watch.begin(this, true);
        // the first question can be quicker than the start, and hear of the film from before
        if (started) clock.postDelayed(() -> { if (shown) Watch.begin(this, true); }, 1500);
        if (!started || notes.contains("asked") || Watch.wanted(this)) return;
        clock.removeCallbacks(question);
        clock.postDelayed(question, 2500);          // not under the finger that has just pressed Play
    }

    private final Runnable question = () -> {
        if (isDestroyed() || !shown || notes.contains("asked")) return;
        ask();
    };

    private void ask() {
        notes.edit().putBoolean("asked", true).apply();
        new AlertDialog.Builder(this).setMessage(R.string.controls_ask)
                .setPositiveButton(R.string.yes, (d, w) -> controls(true))
                .setNegativeButton(R.string.no, (d, w) -> controls(false)).show();
    }

    private void controls(boolean on) {
        notes.edit().putBoolean("asked", true).apply();
        Watch.want(this, on);
        if (on && !Watch.wanted(this)) {
            if (Build.VERSION.SDK_INT >= 33
                    && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
                    && !notes.getBoolean("refused", false))
                requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, MAY);
            // Android does not ask twice: there it is switched on again
            else
                startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                        .putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()));
        }
        if (on) Watch.begin(this, true);
        row();
    }

    @Override public void onRequestPermissionsResult(int number, String[] what, int[] said) {
        if (number != MAY || said.length == 0) return;
        if (said[0] == PackageManager.PERMISSION_GRANTED) Watch.begin(this, true);
        else {
            Watch.want(this, false);
            if (!shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS))
                notes.edit().putBoolean("refused", true).apply();
        }
        row();
    }

    /** The switch for them, at the end of the first page, after "Settings" and "TV input". The page knows nothing of it: a
     * browser has no lock screen */
    private void row() {
        page.evaluateJavascript("(words => {"
                + " const at = document.getElementById('to-input'), like = document.getElementById('to-look');"
                + " if (!at || !like) return;"
                + " let b = document.getElementById('to-lock');"
                + " if (!b) {"
                + " b = document.createElement('button'); b.id = 'to-lock'; b.type = 'button'; b.className = 'more';"
                + " b.innerHTML = '<svg class=\"icon\" aria-hidden=\"true\"><use href=\"#i-remote\"/></svg>"
                + "<span></span>';"
                + " b.onclick = () => { location.href = '" + CONTROLS + "'; };"
                + " at.after(b);"
                + " new MutationObserver(() => { b.hidden = like.hidden; })"
                + ".observe(like, { attributes: true, attributeFilter: ['hidden'] }); }"
                + " b.lastChild.textContent = words; b.hidden = like.hidden;"
                + " })("
                + JSONObject.quote(getString(Watch.wanted(this) ? R.string.controls_on : R.string.controls_off))
                + ")", null);
    }

    // ---- no answer

    private TextView text(TextView v, String words, int size, int color) {
        v.setText(words);
        v.setTextSize(size);
        v.setTextColor(getColor(color));
        v.setGravity(Gravity.CENTER);
        return v;
    }

    private View notThere() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setGravity(Gravity.CENTER);
        box.setPadding(px(16), 0, px(16), 0);
        TextView says = text(new TextView(this), getString(R.string.silent), 20, R.color.text);
        says.setTypeface(Typeface.DEFAULT_BOLD);
        TextView hint = text(new TextView(this), getString(R.string.home_only), 17, R.color.dim);
        hint.setPadding(0, px(6), 0, px(28));
        box.addView(says);
        box.addView(hint);
        box.addView(button(getString(R.string.again), R.drawable.go, v -> open()),
                new LinearLayout.LayoutParams(px(300), px(54)));
        FrameLayout all = new FrameLayout(this);
        all.addView(box);
        FrameLayout.LayoutParams low =
                new FrameLayout.LayoutParams(px(300), px(54), Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
        low.bottomMargin = px(32);
        all.addView(button(getString(R.string.another), 0, v -> choices()), low);
        all.setVisibility(View.GONE);
        return all;
    }

    @Override protected void onResume() {
        super.onResume();
        // the page goes on asking: first the box shows again that it is ours
        if (came) gate.shut();
        came = shown = true;
        page.onResume();
        row();                                      // Android's settings may have switched it off meanwhile
        // now, and not only when the app is left: a phone that is locked from here lets nothing begin any more
        if (!failed && place != null) Watch.begin(this, false);
        if (notThere.getVisibility() == View.VISIBLE) open();
    }

    @Override protected void onPause() {
        page.onPause();
        shown = false;
        if (!failed && place != null) Watch.begin(this, false);
        CookieManager.getInstance().flush();        // the pass for the box, should Android end the app
        super.onPause();
    }

    /** Back closes what is open on the page, and then the app goes to the background as it is. */
    @Override public void onBackPressed() {
        if (find.getVisibility() == View.VISIBLE) { if (place != null) open(); else moveTaskToBack(true); return; }
        page.evaluateJavascript(
                "(() => { const s = document.querySelector('dialog[open]');"
                + " if (s) { s.close(); return true } return false })()",
                closed -> { if (!"true".equals(closed)) moveTaskToBack(true); });
    }

    @Override protected void onDestroy() {
        quiet();
        hush();
        page.destroy();
        super.onDestroy();
    }
}

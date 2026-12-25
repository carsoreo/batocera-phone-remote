package com.carsoreo.batoceraphone;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;

/** The picture behind the player's words. Android lays title and buttons right over it, and a poster can be white where
 * they stand: so it is wide, as the player is, and dark on the left and below, where the words and the buttons are. */
final class Picture {
    private static final int WIDTH = 800, HEIGHT = 450;

    private Picture() { }

    /** whole: a game's cover, which has any shape and is known by all of it. Else it fills the player: a wide picture,
     * or the upper part of a poster, where the faces are */
    static Bitmap calm(Bitmap from, boolean whole) {
        Bitmap to = Bitmap.createBitmap(WIDTH, HEIGHT, Bitmap.Config.ARGB_8888);
        Canvas on = new Canvas(to);
        Paint soft = new Paint(Paint.FILTER_BITMAP_FLAG | Paint.ANTI_ALIAS_FLAG);
        if (whole) {
            // its own colours, out of focus, and the cover itself between the words and the button
            Bitmap few = Bitmap.createScaledBitmap(from, 8, 5, true);
            on.drawBitmap(few, null, new Rect(0, 0, WIDTH, HEIGHT), soft);
            on.drawColor(0x66000000);
            float high = HEIGHT * .78f, wide = Math.min(high * from.getWidth() / from.getHeight(), WIDTH * .42f);
            high = wide * from.getHeight() / from.getWidth();
            float x = WIDTH * .56f, y = HEIGHT * .46f;
            on.drawBitmap(from, null, new RectF(x - wide / 2, y - high / 2, x + wide / 2, y + high / 2), soft);
        } else {
            int w = from.getWidth(), h = from.getHeight(), high = Math.min(h, w * HEIGHT / WIDTH);
            int wide = Math.min(w, h * WIDTH / HEIGHT), top = (h - high) / (h > w ? 4 : 2);
            on.drawBitmap(from, new Rect((w - wide) / 2, top, (w + wide) / 2, top + high),
                    new Rect(0, 0, WIDTH, HEIGHT), soft);
            on.drawColor(0x1A000000);
        }
        shade(on, 0, 0, WIDTH * .7f, 0, 0x73000000);
        shade(on, 0, HEIGHT, 0, HEIGHT * .5f, 0x66000000);
        return to;
    }

    private static void shade(Canvas on, float x, float y, float toX, float toY, int dark) {
        Paint paint = new Paint();
        paint.setShader(new LinearGradient(x, y, toX, toY, dark, 0, Shader.TileMode.CLAMP));
        on.drawRect(0, 0, WIDTH, HEIGHT, paint);
    }
}

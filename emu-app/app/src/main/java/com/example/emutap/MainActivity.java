package com.example.emutap;

import android.app.Activity;
import android.graphics.Color;
import android.os.Bundle;
import android.view.Gravity;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

public class MainActivity extends Activity {
    private int count = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setBackgroundColor(Color.rgb(13, 59, 102));
        int pad = (int) (32 * getResources().getDisplayMetrics().density);
        root.setPadding(pad, pad, pad, pad);

        TextView title = new TextView(this);
        title.setText("Emulator Tap Test");
        title.setTextSize(30);
        title.setTextColor(Color.WHITE);
        title.setGravity(Gravity.CENTER);

        final TextView counter = new TextView(this);
        counter.setText("Count: 0");
        counter.setTextSize(56);
        counter.setTextColor(Color.WHITE);
        counter.setGravity(Gravity.CENTER);
        counter.setContentDescription("counter");

        Button button = new Button(this);
        button.setText("TAP ME");
        button.setTextSize(36);
        button.setContentDescription("tap-button");
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.MATCH_PARENT,
                (int) (160 * getResources().getDisplayMetrics().density));
        bp.topMargin = pad;
        button.setLayoutParams(bp);
        button.setOnClickListener(v -> {
            count++;
            counter.setText("Count: " + count);
        });

        root.addView(title);
        root.addView(counter);
        root.addView(button);
        setContentView(root);
    }
}

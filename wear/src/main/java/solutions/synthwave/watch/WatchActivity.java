package solutions.synthwave.watch;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.ComponentName;
import android.content.Intent;
import android.content.SharedPreferences;
import android.net.Uri;
import android.os.Bundle;
import android.widget.TextView;
import android.view.Gravity;

import androidx.wear.watchface.complications.datasource.ComplicationDataSourceUpdateRequester;

public class WatchActivity extends Activity {
    static final String STORE = "watch_pairing";

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        SharedPreferences prefs = getSharedPreferences(STORE, MODE_PRIVATE);
        Uri link = getIntent().getData();
        if (link != null && "synthpulse-watch".equals(link.getScheme()) && "pair".equals(link.getHost())) {
            String origin = link.getQueryParameter("base");
            String key = link.getQueryParameter("key");
            Uri base = origin == null ? Uri.EMPTY : Uri.parse(origin);
            if (!"https".equals(base.getScheme()) || base.getHost() == null || base.getUserInfo() != null
                    || base.getQuery() != null || base.getFragment() != null || !origin.endsWith("/")
                    || key == null || !key.matches("[A-Za-z0-9_-]{43}")) {
                message("Ongeldige koppeling."); return;
            }
            new AlertDialog.Builder(this).setTitle("Wijzerplaat koppelen?")
                .setMessage(base.getAuthority()).setNegativeButton("Terug", (d,w) -> finish())
                .setPositiveButton("Koppel", (d,w) -> {
                    prefs.edit().putString("base", origin).putString("key", key).apply();
                    ComplicationDataSourceUpdateRequester.create(this, new ComponentName(this, WaitingCount.class)).requestUpdateAll();
                    message("Gekoppeld. Kies ‘Wacht op jou’ op je wijzerplaat.");
                }).show();
            return;
        }
        String base = prefs.getString("base", "");
        if (base.isEmpty()) { message("Open SynthPulse in je browser. Kies Meer → Wijzerplaat → Koppel."); return; }
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(base + "watch?view=attention&first=1")));
            finish();
        } catch (ActivityNotFoundException error) { message("Installeer een browser op je horloge."); }
    }

    private void message(String text) {
        TextView view = new TextView(this);
        view.setGravity(Gravity.CENTER);
        int inset = getResources().getDisplayMetrics().widthPixels / 7;
        view.setPadding(inset, 0, inset, 0);
        view.setText(text);
        setContentView(view);
    }
}

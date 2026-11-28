package solutions.synthwave.watch;

import android.app.PendingIntent;
import android.content.Intent;
import android.content.SharedPreferences;
import androidx.wear.watchface.complications.data.*;
import androidx.wear.watchface.complications.datasource.*;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import javax.net.ssl.HttpsURLConnection;
import org.json.JSONObject;

public class WaitingCount extends ComplicationDataSourceService {
    private final ExecutorService worker = Executors.newSingleThreadExecutor();

    @Override public void onComplicationRequest(ComplicationRequest request, ComplicationRequestListener listener) {
        worker.execute(() -> {
            String label = "–";
            SharedPreferences prefs = getSharedPreferences(WatchActivity.STORE, MODE_PRIVATE);
            String base = prefs.getString("base", "");
            String key = prefs.getString("key", "");
            HttpsURLConnection conn = null;
            try {
                if (!key.isEmpty() && base.startsWith("https://")) {
                    conn = (HttpsURLConnection)new URL(base + "watch-count").openConnection();
                    conn.setInstanceFollowRedirects(false);
                    conn.setConnectTimeout(3500); conn.setReadTimeout(3500);
                    conn.setRequestProperty("X-SynthPulse-Watch", key);
                    if (conn.getResponseCode() == 200) {
                        try (BufferedReader reader = new BufferedReader(new InputStreamReader(conn.getInputStream(), StandardCharsets.UTF_8))) {
                            String json = reader.readLine();
                            int count = new JSONObject(json).getInt("count");
                            label = count > 99 ? "99+" : String.valueOf(Math.max(count, 0));
                        }
                    }
                }
            } catch (Exception unavailable) { /* A dash marks an unavailable count. */ }
            finally { if (conn != null) conn.disconnect(); }
            try { listener.onComplicationData(data(label)); }
            catch (android.os.RemoteException disconnected) { /* The face was removed before delivery. */ }
        });
    }

    private ShortTextComplicationData data(String number) {
        PlainComplicationText label = new PlainComplicationText.Builder(number).build();
        PlainComplicationText description = new PlainComplicationText.Builder("Wacht op jou · " + number).build();
        PendingIntent open = PendingIntent.getActivity(this, 0, new Intent(this, WatchActivity.class),
                PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        return new ShortTextComplicationData.Builder(label, description).setTapAction(open).build();
    }

    @Override public ComplicationData getPreviewData(ComplicationType type) {
        return type == ComplicationType.SHORT_TEXT ? data("2") : null;
    }

    @Override public void onDestroy() { worker.shutdown(); super.onDestroy(); }
}

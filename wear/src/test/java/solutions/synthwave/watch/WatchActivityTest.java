package solutions.synthwave.watch;

import android.app.AlertDialog;
import android.content.Intent;
import android.net.Uri;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowAlertDialog;

import static org.junit.Assert.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=33)
@org.robolectric.annotation.ConscryptMode(org.robolectric.annotation.ConscryptMode.Mode.OFF)
public class WatchActivityTest {
    @Test public void pairsOnlyAfterConfirmationAndOpensTheFirstQuestionInTheBrowser() {
        String key = "a".repeat(43);
        Uri uri = new Uri.Builder().scheme("synthpulse-watch").authority("pair")
                .appendQueryParameter("base","https://agent.example/watch-app/")
                .appendQueryParameter("key",key).build();
        WatchActivity pairing = Robolectric.buildActivity(WatchActivity.class,new Intent(Intent.ACTION_VIEW,uri)).setup().get();
        assertFalse(pairing.getSharedPreferences(WatchActivity.STORE,0).contains("key"));
        AlertDialog dialog = ShadowAlertDialog.getLatestAlertDialog();
        assertNotNull(dialog);
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).performClick();
        Shadows.shadowOf(android.os.Looper.getMainLooper()).idle();
        assertEquals(key,pairing.getSharedPreferences(WatchActivity.STORE,0).getString("key",""));
        WatchActivity open = Robolectric.buildActivity(WatchActivity.class).setup().get();
        assertEquals("https://agent.example/watch-app/watch?view=attention&first=1",
                Shadows.shadowOf(open).getNextStartedActivity().getDataString());
    }

    @Test public void rejectsAnInsecurePairingLink() {
        Uri uri=Uri.parse("synthpulse-watch://pair?base=http%3A%2F%2Fagent.example%2F&key="+"b".repeat(43));
        WatchActivity pairing=Robolectric.buildActivity(WatchActivity.class,new Intent(Intent.ACTION_VIEW,uri)).setup().get();
        assertNull(ShadowAlertDialog.getLatestAlertDialog());
        assertFalse(pairing.getSharedPreferences(WatchActivity.STORE,0).contains("base"));
    }
}

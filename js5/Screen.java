import java.awt.Rectangle;
import java.awt.Robot;
import java.awt.event.InputEvent;
import java.awt.image.BufferedImage;
import java.io.File;
import java.util.Arrays;
import java.util.concurrent.TimeUnit;
import javax.imageio.ImageIO;

/** Separate Xvfb observer. Never load client classes, send keys or press Login. */
public final class Screen {
    private static final Rectangle CLIENT = new Rectangle(765, 503);
    private static final int WELCOME = 0xe0998d1a;
    private static final int FORM = 0x7ea84670;

    private static int panel(BufferedImage frame) {
        // Match the reference dialog including its labels, outside the flames.
        // Mask only the blinking username caret.
        int[] pixels = frame.getRGB(212, 206, 340, 144, null, 0, 340);
        for (int y = 250; y < 269; y++) {
            int start = (y - 206) * 340 + 342 - 212;
            Arrays.fill(pixels, start, start + 24, 0);
        }
        return Arrays.hashCode(pixels);
    }

    private static void save(BufferedImage frame, String name) throws Exception {
        System.out.printf("%s %08x %d%n", name, panel(frame), System.currentTimeMillis());
        ImageIO.write(frame, "png", new File(name + ".png"));
    }

    private static void click(Robot robot, int y) {
        robot.mouseMove(462, y);
        robot.delay(60);
        robot.mousePress(InputEvent.BUTTON1_DOWN_MASK);
        robot.delay(60);
        robot.mouseRelease(InputEvent.BUTTON1_DOWN_MASK);
    }

    private static void await(Robot robot, int expected, String name, int seconds) throws Exception {
        long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(seconds);
        boolean loading = false;
        boolean progress = false;
        while (System.nanoTime() < deadline) {
            BufferedImage frame = robot.createScreenCapture(CLIENT);
            if (panel(frame) == expected) {
                save(frame, name);
                return;
            }
            if (frame.getRGB(230, 233) == 0xff8c1111) {
                if (!loading) {
                    save(frame, "loading");
                    loading = true;
                } else if (!progress && frame.getRGB(382, 100) != 0xff000000) {
                    save(frame, "progress");
                    progress = true;
                }
            }
            robot.delay(30);
        }
        save(robot.createScreenCapture(CLIENT), "timeout");
        throw new IllegalStateException("Did not reach " + name);
    }

    public static void main(String[] args) throws Exception {
        var robot = new Robot();
        System.out.println("watching");
        await(robot, WELCOME, "welcome", 90);
        if (System.in.read() != 1) {
            throw new IllegalStateException("Missing cache settlement signal");
        }
        await(robot, WELCOME, "settled", 5);
        click(robot, 291); // Existing User
        await(robot, FORM, "form", 5);
        click(robot, 321); // Cancel
        await(robot, WELCOME, "returned", 5);
    }
}

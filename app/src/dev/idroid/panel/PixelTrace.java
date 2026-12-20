// SPDX-License-Identifier: GPL-3.0-or-later
package dev.idroid.panel;

import android.os.SystemClock;
import java.util.ArrayDeque;

/** Bounded, process-local timeline. No per-frame calls into Java, screen or touch contents. */
final class PixelTrace {
    private static final ArrayDeque<String> lines = new ArrayDeque<>();
    private static long last, lastLink;
    private static final String HEADER =
            "Time = elapsedRealtime ms. Per-window counts; fps = count * 1000 / windowMs. "
            + "Glass counts unique present fence timestamps when supplied, not all submissions. "
            + "Idle intervals included. Percentiles rounded to ms, 250 means >=250, -1 unavailable. "
            + "Thermal status uses Android PowerManager 0..6. cpuMs is Android app process only.\n"
            + "t windowMs cpuMs thermal saver connected panelOn requestedHz displayHz linkFrames"
            + " submitted superseded unavailable glass missingFence nonIncreasing intervals"
            + " p50ms p95ms p99ms maxUs over25ms over50ms readyToGlassMeanUs"
            + " width height gpuLink layer shown hidden suspended generation power alphaPermille monoMs touchEvents\n";
    private static long cpu;
    // Main thread only. No positions, identifiers or event payloads.
    private static int touches;
    static void touch() { ++touches; }

    private static void append(String line) {
        if (lines.size() >= 900) lines.removeFirst();
        lines.addLast(line);
        android.util.Log.i("PixelTrace", line);
    }

    static synchronized void event(String what) {
        append(SystemClock.elapsedRealtime() + " # " + what);
    }

    static synchronized void start(PanelView panel) {
        if (DisplayLink.LOADED) DisplayLink.readFrameStats(true);
        touches = 0;
        last = SystemClock.elapsedRealtime();
        lastLink = panel.performanceSnapshot().linkFrames;
        cpu = android.os.Process.getElapsedCpuTime();
        event("start wallMs=" + System.currentTimeMillis());
    }

    static synchronized void sample(PanelView panel, int heat, boolean saver) {
        long now = SystemClock.elapsedRealtime();
        if (now <= last) return;
        long used = android.os.Process.getElapsedCpuTime();
        PanelView.PerformanceSnapshot p = panel.performanceSnapshot();
        android.view.Display d = panel.getDisplay();
        long[] stats = DisplayLink.LOADED ? DisplayLink.readFrameStats(false) : null;
        StringBuilder b = new StringBuilder(160).append(now).append(' ').append(now - last)
                .append(' ').append(used - cpu).append(' ').append(heat).append(' ').append(saver ? 1 : 0)
                .append(' ').append(p.connected ? 1 : 0).append(' ').append(p.panelOn ? 1 : 0)
                .append(' ').append(p.requestedHz).append(' ').append(d == null ? 0 : d.getRefreshRate())
                .append(' ').append(Math.max(0, p.linkFrames - lastLink));
        if (stats != null) for (long x : stats) b.append(' ').append(x);
        else b.append(" no-native-layer");
        b.append(' ').append(SystemClock.uptimeMillis()).append(' ').append(touches);
        touches = 0;
        append(b.toString());
        cpu = used;
        lastLink = p.linkFrames;
        last = now;
    }

    static synchronized String snapshot() {
        return HEADER + String.join("\n", lines) + "\n";
    }
}

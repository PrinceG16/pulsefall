package com.example.pulsefall;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RectF;
import android.os.SystemClock;
import android.view.MotionEvent;
import android.view.View;
import org.json.JSONArray;
import org.json.JSONObject;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;

/** Four-lane renderer and input judge. All chart positions use the supplied playback timeline. */
public class GameView extends View {
    public interface Timeline {
        long positionMs();
        long durationMs();
        boolean isPlaying();
        default long positionAtUptimeMs(long eventUptime, long finishObservedUptime) {
            return finishObservedUptime < 0
                    ? positionMs()-(SystemClock.uptimeMillis()-eventUptime)
                    : Math.min(durationMs(), durationMs()-(finishObservedUptime-eventUptime));
        }
    }
    public interface Callbacks {
        void onFinished(int score, int hits, int total);
        void onRetry();
        void onPause();
    }
    private static final int BG = Color.rgb(10, 13, 30);
    private static final int LINE = Color.rgb(236, 243, 255);
    private static final int[] LANE = {Color.rgb(78, 222, 216), Color.rgb(108, 159, 255),
            Color.rgb(187, 137, 255), Color.rgb(255, 139, 180)};
    private static final long WINDOW = 150;
    private static final long HOLD_GRACE = 120;
    // A display frame can be drawn before an older touch event is dispatched.
    private static final long INPUT_DISPATCH_GRACE = 100;
    private static final long APPROACH = 1800;
    private static class Note {
        long at, duration;
        int lane, state; // 0 pending, 1 held, 2 complete, 3 missed
        int points;
        Note(long at, int lane, long duration) { this.at=at; this.lane=lane; this.duration=duration; }
    }
    private final ArrayList<Note> notes = new ArrayList<>();
    private final HashMap<Integer, Note> fingers = new HashMap<>();
    private static class Input {
        final long at, order;
        final int pointer, lane, kind; // 0 down, 1 up, 2 cancel
        Input(long at, long order, int pointer, int lane, int kind) {
            this.at=at; this.order=order; this.pointer=pointer; this.lane=lane; this.kind=kind;
        }
    }
    private final ArrayList<Input> inputHistory = new ArrayList<>();
    private long lastAdvance = Long.MIN_VALUE, inputOrder;
    private final Timeline timeline;
    private final Callbacks callbacks;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF rect = new RectF();
    private final Path holdArrow = new Path();
    private int score, hits, combo, bestCombo;
    private String feedback = "";
    private long feedbackUntil;
    private boolean completed;
    // Leave time for touches already queued at the end of the recording.
    private long finishObservedUptime = -1;
    private float left, laneWidth, hitY, top, bottom;

    public GameView(Context context, JSONObject chart, Timeline timeline, Callbacks callbacks) {
        super(context);
        this.timeline=timeline;
        this.callbacks=callbacks;
        setFocusable(true);
        JSONArray array = chart == null ? null : chart.optJSONArray("notes");
        if (array != null) for (int i=0; i<array.length(); i++) {
            JSONObject value = array.optJSONObject(i);
            if (value == null) continue;
            long at=value.optLong("timeMs", -1), duration=value.optLong("durationMs", 0);
            int lane=value.optInt("lane", -1);
            if (at >= 0 && lane >= 0 && lane < 4 && duration >= 0) notes.add(new Note(at,lane,duration));
        }
        Collections.sort(notes, (a,b) -> Long.compare(a.at,b.at));
    }
    private float dp(float value) { return value * getResources().getDisplayMetrics().density; }
    private void color(int c) { paint.setColor(c); paint.setStyle(Paint.Style.FILL); }
    private void text(Canvas c, String s, float x, float y, float size, int color, Paint.Align align) {
        color(color); paint.setTextAlign(align); paint.setTextSize(size); paint.setFakeBoldText(true);
        c.drawText(s,x,y,paint);
    }
    @Override protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        super.onSizeChanged(w,h,oldw,oldh);
        left=dp(12); laneWidth=(w-2*left)/4f; top=dp(92); bottom=h-dp(12); hitY=h-dp(95);
    }
    private float y(long at, long now) { return hitY - (at-now)*(hitY-top)/(float)APPROACH; }
    private void drawRound(Canvas c, float l, float t, float r, float b, float radius, int col) {
        rect.set(l,t,r,b); color(col); c.drawRoundRect(rect,radius,radius,paint);
    }
    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        long now = Math.max(0, timeline.positionMs());
        if (timeline.isPlaying()) advance(now - INPUT_DISPATCH_GRACE);
        canvas.drawColor(BG);
        float w=getWidth();
        for (int i=0;i<4;i++) {
            float l=left+i*laneWidth;
            drawRound(canvas,l+dp(2),top,l+laneWidth-dp(2),bottom,dp(8),i%2==0?0xff161b36:0xff1c203e);
            color(0x283f5175); canvas.drawRect(l+laneWidth-dp(1),top,l+laneWidth,bottom,paint);
        }
        color(0x277beded); canvas.drawRect(left,hitY-dp(7),w-left,hitY+dp(7),paint);
        color(LINE); canvas.drawRect(left,hitY-dp(1),w-left,hitY+dp(1),paint);
        canvas.save(); canvas.clipRect(left,top,w-left,bottom);
        for (Note note:notes) {
            if (note.state==2 || note.state==3) continue;
            float head=y(note.at,now), tail=y(note.at+note.duration,now);
            if (head < top-dp(60) || tail > bottom+dp(60)) continue;
            float l=left+note.lane*laneWidth+dp(7), r=left+(note.lane+1)*laneWidth-dp(7);
            if (note.duration>0) {
                float boundedHead = note.state==1 ? Math.min(head,hitY) : head;
                drawRound(canvas,l+dp(8),tail,r-dp(8),boundedHead,dp(8),(LANE[note.lane]&0x00ffffff)|0x70000000);
                drawRound(canvas,l+dp(8),tail-dp(4),r-dp(8),tail+dp(4),dp(4),LANE[note.lane]);
                // A notched end makes holds distinguishable without relying on color.
                holdArrow.reset(); holdArrow.moveTo((l+r)/2,tail-dp(8)); holdArrow.lineTo((l+r)/2-dp(6),tail); holdArrow.lineTo((l+r)/2+dp(6),tail); holdArrow.close(); color(LANE[note.lane]); canvas.drawPath(holdArrow,paint);
            }
            float displayedHead=note.state==1 ? hitY : head;
            drawRound(canvas,l,displayedHead-dp(12),r,displayedHead+dp(12),dp(7),LANE[note.lane]);
            drawRound(canvas,l+dp(3),displayedHead-dp(9),r-dp(3),displayedHead-dp(6),dp(2),0x99ffffff);
        }
        canvas.restore();
        text(canvas,"PULSEFALL",left,dp(31),dp(14),0xff9aa9c7,Paint.Align.LEFT);
        text(canvas,"SCORE " + score,left,dp(61),dp(19),LINE,Paint.Align.LEFT);
        text(canvas,"Ⅱ",w-left,dp(58),dp(28),LINE,Paint.Align.RIGHT);
        if (combo>1) text(canvas,combo+" COMBO",w/2,dp(90),dp(16),LINE,Paint.Align.CENTER);
        if (SystemClock.uptimeMillis()<feedbackUntil) text(canvas,feedback,w/2,hitY-dp(32),dp(16),LINE,Paint.Align.CENTER);
        long duration=timeline.durationMs();
        if (!completed && duration>0 && now>=duration) {
            if (finishObservedUptime < 0) finishObservedUptime = SystemClock.uptimeMillis();
            if (SystemClock.uptimeMillis()-finishObservedUptime >= 500) {
                advance(Long.MAX_VALUE/4);
                completed=true;
                post(() -> callbacks.onFinished(score,hits,notes.size()));
            }
        }
        if (!completed && timeline.isPlaying()) postInvalidateOnAnimation();
    }
    private void showFeedback(String value) { feedback=value; feedbackUntil=SystemClock.uptimeMillis()+420; }
    private void successful(Note n, String grade) {
        n.state=2; hits++; combo++; bestCombo=Math.max(bestCombo,combo); score+=n.points; showFeedback(grade);
    }
    private void fail(Note n, String reason) {
        if (n.state==2 || n.state==3) return;
        n.state=3; combo=0; showFeedback(reason);
    }
    private void advance(long now) {
        lastAdvance=Math.max(lastAdvance,now);
        for (Note n:notes) {
            if (n.state==0 && now>n.at+WINDOW) fail(n,"MISS");
            else if (n.state==1 && now>=n.at+n.duration) {
                successful(n,"HOLD ✓");
                fingers.values().remove(n);
            }
        }
    }
    /** Apply inputs in event-time order. A delayed event rewinds the state and replays
     * the history, so a frame that already displayed a miss cannot change the score. */
    private void record(Input input) {
        inputHistory.add(input);
        if (input.at >= lastAdvance) {
            advance(input.at);
            apply(input);
        } else {
            long horizon=lastAdvance;
            Collections.sort(inputHistory, (a,b) -> {
                int comparison=Long.compare(a.at,b.at);
                return comparison != 0 ? comparison : Long.compare(a.order,b.order);
            });
            for (Note n:notes) { n.state=0; n.points=0; }
            fingers.clear(); score=hits=combo=bestCombo=0; lastAdvance=Long.MIN_VALUE;
            for (Input previous:inputHistory) { advance(previous.at); apply(previous); }
            advance(horizon);
        }
        invalidate();
    }
    private void apply(Input input) {
        if (input.kind==2) {
            for (Note n:new ArrayList<>(fingers.values())) fail(n,"HOLD BROKEN");
            fingers.clear(); return;
        }
        if (input.kind==1) {
            Note n=fingers.remove(input.pointer);
            if (n==null || n.state!=1) return;
            if (input.at<n.at+n.duration-HOLD_GRACE) fail(n,"HOLD BROKEN");
            else successful(n,"HOLD ✓");
            return;
        }
        Note best=null; long diff=Long.MAX_VALUE;
        for (Note n:notes) if (n.state==0 && n.lane==input.lane) {
            long d=Math.abs(n.at-input.at);
            if (d<diff) { diff=d; best=n; }
        }
        if (best==null || diff>WINDOW) { combo=0; showFeedback("MISS"); return; }
        long error=input.at-best.at;
        String grade=diff<=45?"PERFECT":(error<0?"EARLY":"LATE");
        best.points=diff<=45?1000:700;
        if (best.duration>0) { best.state=1; fingers.put(input.pointer,best); showFeedback(grade); }
        else successful(best,grade);
    }
    /** End active gestures on interruption; a finger lifted while paused must not
     * silently complete a hold after playback resumes. */
    public void suspendInputs() {
        record(new Input(timeline.positionMs(),inputOrder++,-1,-1,2));
    }
    @Override public boolean onTouchEvent(MotionEvent e) {
        if (completed || !timeline.isPlaying()) return true;
        int index=e.getActionIndex(), action=e.getActionMasked();
        float x=e.getX(index), py=e.getY(index);
        if ((action==MotionEvent.ACTION_DOWN || action==MotionEvent.ACTION_POINTER_DOWN)
                && py<top && x>getWidth()-dp(72)) { callbacks.onPause(); return true; }
        long at=timeline.positionAtUptimeMs(e.getEventTime(),finishObservedUptime);
        if (action==MotionEvent.ACTION_DOWN || action==MotionEvent.ACTION_POINTER_DOWN) {
            if (x<left || x>=getWidth()-left || py<top) return true;
            int lane=Math.min(3,(int)((x-left)/laneWidth));
            record(new Input(at,inputOrder++,e.getPointerId(index),lane,0));
        } else if (action==MotionEvent.ACTION_UP || action==MotionEvent.ACTION_POINTER_UP) {
            record(new Input(at,inputOrder++,e.getPointerId(index),-1,1));
        } else if (action==MotionEvent.ACTION_CANCEL) {
            record(new Input(at,inputOrder++,-1,-1,2));
        }
        return true;
    }
}

"""Run the actual Android GameView judge on a JVM using minimal UI stubs.

This checks judge logic, not Android's audio clock, event dispatch, or rendering.
Run: python3 -m unittest discover -s tests -p 'test_gameview_timing.py'
"""
from pathlib import Path
import subprocess
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
STUBS = {
'android/content/Context.java': '''package android.content; public class Context {}''',
'android/content/res/Resources.java': '''package android.content.res; public class Resources { public android.util.DisplayMetrics getDisplayMetrics(){return new android.util.DisplayMetrics();}}''',
'android/util/DisplayMetrics.java': '''package android.util; public class DisplayMetrics { public float density=1; }''',
'android/os/SystemClock.java': '''package android.os; public class SystemClock { public static long now; public static long uptimeMillis(){return now;} }''',
'android/view/View.java': '''package android.view; public class View { public View(android.content.Context c){} public void setFocusable(boolean x){} public android.content.res.Resources getResources(){return new android.content.res.Resources();} protected void onSizeChanged(int w,int h,int ow,int oh){} protected void onDraw(android.graphics.Canvas c){} public int getWidth(){return 400;} public int getHeight(){return 800;} public void postInvalidateOnAnimation(){} public void invalidate(){} public boolean post(Runnable r){r.run();return true;} public boolean onTouchEvent(MotionEvent e){return false;} }''',
'android/view/MotionEvent.java': '''package android.view; public class MotionEvent { public static final int ACTION_DOWN=0,ACTION_UP=1,ACTION_CANCEL=3,ACTION_POINTER_DOWN=5,ACTION_POINTER_UP=6; final int action,id; final long time; final float x,y; public MotionEvent(int a,int id,long t,float x,float y){this.action=a;this.id=id;this.time=t;this.x=x;this.y=y;} public int getActionIndex(){return 0;} public int getActionMasked(){return action;} public int getPointerId(int i){return id;} public long getEventTime(){return time;} public float getX(int i){return x;} public float getY(int i){return y;} }''',
'android/graphics/Color.java': '''package android.graphics; public class Color { public static int rgb(int r,int g,int b){return 0xff000000|(r<<16)|(g<<8)|b;} }''',
'android/graphics/Canvas.java': '''package android.graphics; public class Canvas { public void drawText(String s,float x,float y,Paint p){} public void drawRoundRect(RectF r,float rx,float ry,Paint p){} public void drawColor(int c){} public void drawRect(float a,float b,float c,float d,Paint p){} public void save(){} public void clipRect(float a,float b,float c,float d){} public void restore(){} public void drawPath(Path p,Paint q){} }''',
'android/graphics/Paint.java': '''package android.graphics; public class Paint { public static final int ANTI_ALIAS_FLAG=1; public enum Style{FILL} public enum Align{LEFT,RIGHT,CENTER} public Paint(int f){} public void setColor(int c){} public void setStyle(Style s){} public void setTextAlign(Align a){} public void setTextSize(float s){} public void setFakeBoldText(boolean b){} }''',
'android/graphics/Path.java': '''package android.graphics; public class Path { public void reset(){} public void moveTo(float x,float y){} public void lineTo(float x,float y){} public void close(){} }''',
'android/graphics/RectF.java': '''package android.graphics; public class RectF { public void set(float l,float t,float r,float b){} }''',
'org/json/JSONObject.java': '''package org.json; import java.util.*; public class JSONObject { Map<String,Object> m=new HashMap<>(); public JSONObject put(String k,Object v){m.put(k,v);return this;} public JSONArray optJSONArray(String k){return (JSONArray)m.get(k);} public long optLong(String k,long d){Object v=m.get(k);return v==null?d:((Number)v).longValue();} public int optInt(String k,int d){Object v=m.get(k);return v==null?d:((Number)v).intValue();} }''',
'org/json/JSONArray.java': '''package org.json; import java.util.*; public class JSONArray { List<JSONObject> a=new ArrayList<>(); public JSONArray put(JSONObject o){a.add(o);return this;} public int length(){return a.size();} public JSONObject optJSONObject(int i){return a.get(i);} }''',
}
HARNESS = r'''package com.example.pulsefall;
import android.content.Context; import android.graphics.Canvas; import android.os.SystemClock; import android.view.MotionEvent; import org.json.*; import java.util.*;
public class TimingHarness {
 static class Clock implements GameView.Timeline { long now; boolean playing=true; public long positionMs(){return now;} public long durationMs(){return 4000;} public boolean isPlaying(){return playing;} }
 static class Callbacks implements GameView.Callbacks { int score=-1,hits=-1,total=-1; public void onFinished(int s,int h,int t){score=s;hits=h;total=t;} public void onRetry(){} public void onPause(){} }
 static class View extends GameView { View(JSONObject j,Clock c,Callbacks b){super(new Context(),j,c,b); onSizeChanged(400,800,0,0);} void frame(){onDraw(new Canvas());} }
 static JSONObject note(int time,int lane,int hold){return new JSONObject().put("timeMs",time).put("lane",lane).put("durationMs",hold);}
 static class Event { int action,id,lane; long stamp,dispatch; Event(int a,int i,int l,long t,long d){action=a;id=i;lane=l;stamp=t;dispatch=d;} }
 static int run(int hz,JSONObject[] notes,Event[] events) {
  Clock clock=new Clock(); Callbacks cb=new Callbacks(); JSONArray arr=new JSONArray(); for(JSONObject n:notes)arr.put(n); View v=new View(new JSONObject().put("notes",arr),clock,cb);
  Arrays.sort(events,Comparator.comparingLong(e->e.dispatch)); int next=0; double frame=0;
  while(frame<=5100 || next<events.length){ long f=Math.round(frame); long t=next<events.length?events[next].dispatch:Long.MAX_VALUE;
   if(t<=f && next<events.length){Event e=events[next++];clock.now=Math.min(t,4000);SystemClock.now=t;v.onTouchEvent(new MotionEvent(e.action,e.id,e.stamp,12+47+94*e.lane,600));}
   else {clock.now=Math.min(f,4000);SystemClock.now=f;v.frame(); frame+=1000.0/hz;}
  }
  if(cb.hits<0)throw new AssertionError("completion callback absent"); return cb.hits;
 }
 static void check(String label,int expected,JSONObject[] notes,Event... events){for(int hz:new int[]{60,90,120}){int got=run(hz,notes,events.clone()); if(got!=expected)throw new AssertionError(label+" @ "+hz+" Hz: expected "+expected+" hits; got "+got);}}
 static void pauseResume() {
  Clock c=new Clock(); Callbacks b=new Callbacks(); JSONArray a=new JSONArray().put(note(1000,0,700)).put(note(2100,3,0)); View v=new View(new JSONObject().put("notes",a),c,b);
  c.now=1000; SystemClock.now=1000; v.onTouchEvent(new MotionEvent(0,1,1000,59,600));
  c.now=1200; SystemClock.now=1200; v.suspendInputs(); c.playing=false; v.frame();
  SystemClock.now=6200; v.frame(); c.playing=true;
  c.now=2100; SystemClock.now=7100; v.onTouchEvent(new MotionEvent(0,2,7100,341,600));
  c.now=4000; SystemClock.now=9000; v.frame(); SystemClock.now=9500; v.frame();
  if(b.hits!=1)throw new AssertionError("pause must break active hold and preserve later input; hits="+b.hits);
 }
 static void presentationMappedInput() {
  Clock c=new Clock(){public long positionAtUptimeMs(long eventUptime,long finishObservedUptime){return 1000;}};
  Callbacks b=new Callbacks(); View v=new View(new JSONObject().put("notes",new JSONArray().put(note(1000,0,0))),c,b);
  c.now=1800; SystemClock.now=1800; v.frame();
  v.onTouchEvent(new MotionEvent(0,1,1700,59,600));
  c.now=4000; SystemClock.now=4000; v.frame(); SystemClock.now=4500; v.frame();
  if(b.hits!=1)throw new AssertionError("event must use the supplied presentation-time mapping");
 }
 static void timingWeightedScore() {
  Clock c=new Clock(); Callbacks b=new Callbacks(); JSONArray a=new JSONArray().put(note(1000,0,0)).put(note(2000,3,0)).put(note(2800,1,300)); View v=new View(new JSONObject().put("notes",a),c,b);
  c.now=1000; SystemClock.now=1000; v.onTouchEvent(new MotionEvent(0,1,1000,59,600));
  c.now=1900; SystemClock.now=1900; v.onTouchEvent(new MotionEvent(0,2,1900,341,600));
  c.now=2700; SystemClock.now=2700; v.onTouchEvent(new MotionEvent(0,3,2700,153,600));
  c.now=3100; SystemClock.now=3100; v.onTouchEvent(new MotionEvent(1,3,3100,153,600));
  c.now=4000; SystemClock.now=4000; v.frame(); SystemClock.now=4500; v.frame();
  if(b.hits!=3 || b.score!=2400)throw new AssertionError("timing grades should weight accuracy: hits="+b.hits+", score="+b.score);
 }
 public static void main(String[] args){
  check("window early boundary",1,new JSONObject[]{note(1000,0,0)},new Event(0,1,0,850,850));
  check("window late boundary",1,new JSONObject[]{note(1000,0,0)},new Event(0,1,0,1150,1150));
  check("outside window",0,new JSONObject[]{note(1000,0,0)},new Event(0,1,0,1151,1151));
  check("simultaneous thumbs",2,new JSONObject[]{note(1000,0,0),note(1000,3,0)},new Event(0,1,0,1000,1000),new Event(5,2,3,1000,1000));
  check("hold plus tap",2,new JSONObject[]{note(1000,0,700),note(1300,3,0)},new Event(0,1,0,1000,1000),new Event(5,2,3,1300,1300),new Event(1,1,0,1700,1700));
  check("early hold release",0,new JSONObject[]{note(1000,0,700)},new Event(0,1,0,1000,1000),new Event(1,1,0,1400,1400));
  check("late dispatched valid hit",1,new JSONObject[]{note(1000,0,0)},new Event(0,1,0,1000,1300));
  check("late dispatched broken hold",0,new JSONObject[]{note(1000,0,700)},new Event(0,1,0,1000,1000),new Event(1,1,0,1400,1900));
  check("final note delayed dispatch",1,new JSONObject[]{note(3950,0,0)},new Event(0,1,0,3950,4100));
  JSONObject[] sparse={note(1000,0,0),note(2000,3,0)};
  int dropped=run(1,sparse,new Event[]{new Event(0,1,0,1000,1000),new Event(0,2,3,2000,2000)});
  if(dropped!=2)throw new AssertionError("frame drops changed judgments: "+dropped);
  pauseResume();
  presentationMappedInput();
  timingWeightedScore();
  System.out.println("GameView timing tests passed at 60/90/120 Hz, with dropped frames and pause/resume");
 }
}'''

class GameViewTimingTest(unittest.TestCase):
    def test_judgments_on_jvm(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sources = []
            for path, contents in {**STUBS, 'com/example/pulsefall/TimingHarness.java': HARNESS}.items():
                target = root / path
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(textwrap.dedent(contents), encoding='utf-8')
                sources.append(str(target))
            sources.append(str(ROOT / 'app/src/main/java/com/example/pulsefall/GameView.java'))
            subprocess.run(['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main', '-d', str(root), *sources], check=True)
            subprocess.run(['java', '-cp', str(root), 'com.example.pulsefall.TimingHarness'], check=True)

if __name__ == '__main__':
    unittest.main()

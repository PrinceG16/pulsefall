package com.example.pulsefall;

import android.app.*;
import android.content.*;
import android.graphics.Color;
import android.media.*;
import android.net.Uri;
import android.os.*;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.*;

/** A small offline library and host for the four-lane game. */
public class MainActivity extends Activity {
    private static final int BG=0xff0a0d1e, PANEL=0xff171c36, TEXT=0xffedf4ff, MUTED=0xffa7b5d2, ACCENT=0xff63e2d6;
    private static final int PICK_PACK=41;
    private SongStore store; private android.content.SharedPreferences prefs;
    private LinearLayout root, list; private EditText search; private TextView status; private String difficulty="Normal";
    private boolean onlyFavorites, inGame, needPausePrompt, foreground, needLibrary, importingStarter; private int sortMode; private org.json.JSONArray catalog; private PopupWindow countdown; private int countGeneration; private AlertDialog pauseDialog; private SongStore.Song current; private AudioClock clock; private GameView game;
    private final Handler handler=new Handler(Looper.getMainLooper());
    private final AudioManager.OnAudioFocusChangeListener focusListener=change->{if(change<0)runOnUiThread(()->{if(inGame&&clock!=null&&clock.isPlaying())pauseGame();});};
    private boolean acquireFocus(){AudioManager a=(AudioManager)getSystemService(AUDIO_SERVICE);return a.requestAudioFocus(focusListener,AudioManager.STREAM_MUSIC,AudioManager.AUDIOFOCUS_GAIN)==AudioManager.AUDIOFOCUS_REQUEST_GRANTED;}
    private void releaseFocus(){((AudioManager)getSystemService(AUDIO_SERVICE)).abandonAudioFocus(focusListener);}
    private int screenGeneration;
    private static final String PACK_URL="https://github.com/PrinceG16/pulsefall/releases/latest/download/music-pack.zip";
    private volatile boolean downloadCancelled;
    private volatile HttpURLConnection downloadConnection;
    private volatile Thread downloadThread;
    private ProgressDialog downloadDialog;
    private int downloadGeneration;
    private int dp(float x){return (int)(getResources().getDisplayMetrics().density*x+.5f);}
    @Override public void onCreate(Bundle state){super.onCreate(state); getWindow().setStatusBarColor(BG);getWindow().setNavigationBarColor(BG);store=new SongStore(this);prefs=getSharedPreferences("pulsefall",MODE_PRIVATE);
        try(InputStream in=getAssets().open("catalog.json");ByteArrayOutputStream out=new ByteArrayOutputStream()){byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);catalog=new org.json.JSONObject(out.toString("UTF-8")).getJSONArray("entries");}catch(Exception ignored){catalog=new org.json.JSONArray();}
        importingStarter=!prefs.getBoolean("starter_loaded",false);showLibrary(); if(importingStarter) new Thread(()->{try(InputStream in=getAssets().open("starter.zip")){store.importZip(in,getCacheDir());prefs.edit().putBoolean("starter_loaded",true).apply();runOnUiThread(()->{importingStarter=false;if(!isFinishing()&&!isDestroyed()&&!inGame)showLibrary();});}catch(Exception e){runOnUiThread(()->{importingStarter=false;fillList();toast("Starter unavailable: "+e.getMessage());});}}).start();
    }
    private TextView text(String value,int size,int color){TextView t=new TextView(this);t.setText(value);t.setTextSize(size);t.setTextColor(color);return t;}
    private Button button(String s){Button b=new Button(this);b.setText(s);b.setAllCaps(false);b.setTextColor(TEXT);b.setBackgroundTintList(android.content.res.ColorStateList.valueOf(PANEL));return b;}
    private LinearLayout column(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);return l;}
    private LinearLayout row(){LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.HORIZONTAL);l.setGravity(Gravity.CENTER_VERTICAL);return l;}
    private void base(){root=column();root.setPadding(dp(18),dp(12),dp(18),0);root.setBackgroundColor(BG);setContentView(root);}
    private void showLibrary(){
        screenGeneration++;inGame=false; current=null; base();
        TextView logo=text("PULSEFALL",29,TEXT);logo.setTypeface(null,android.graphics.Typeface.BOLD);root.addView(logo);
        TextView tagline=text("YOUR MUSIC. YOUR MOMENT.",11,ACCENT);tagline.setLetterSpacing(.12f);root.addView(tagline);
        Button download=button("Download available songs");root.addView(download,new LinearLayout.LayoutParams(-1,dp(48)));download.setOnClickListener(v->downloadPack());
        LinearLayout actions=row(); root.addView(actions);
        Button importBtn=button("Import pack");actions.addView(importBtn,new LinearLayout.LayoutParams(0,dp(48),1)); importBtn.setOnClickListener(v->pickPack());
        Button settings=button("Settings");actions.addView(settings,new LinearLayout.LayoutParams(0,dp(48),1));settings.setOnClickListener(v->settings());
        search=new EditText(this);search.setSingleLine(true);search.setTextColor(TEXT);search.setHintTextColor(MUTED);search.setHint("Search songs or artists");search.setTextSize(15);root.addView(search,new LinearLayout.LayoutParams(-1,dp(51)));
        LinearLayout controls=row();root.addView(controls);
        TextView label=text("DIFFICULTY",11,MUTED);controls.addView(label);
        Button level=button(difficulty+" ▾");controls.addView(level,new LinearLayout.LayoutParams(0,dp(48),1));level.setOnClickListener(v->new AlertDialog.Builder(this).setTitle("Choose difficulty").setItems(new String[]{"Easy","Normal","Hard"},(d,i)->{difficulty=new String[]{"Easy","Normal","Hard"}[i];level.setText(difficulty+" ▾");}).show());
        LinearLayout browseControls=row();root.addView(browseControls);
        Button sort=button("Sort: Rank");browseControls.addView(sort,new LinearLayout.LayoutParams(0,dp(48),1));sort.setOnClickListener(v->{sortMode=(sortMode+1)%3;sort.setText("Sort: "+new String[]{"Rank","Song","Artist"}[sortMode]);fillList();});
        Button fav=button(onlyFavorites?"♥ Favorites":"♡ Favorites");browseControls.addView(fav,new LinearLayout.LayoutParams(0,dp(48),1));fav.setOnClickListener(v->{onlyFavorites=!onlyFavorites;fav.setText(onlyFavorites?"♥ Favorites":"♡ Favorites");fillList();});
        status=text("",12,MUTED);root.addView(status);
        ScrollView scroll=new ScrollView(this);root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));list=column();scroll.addView(list);
        search.addTextChangedListener(new TextWatcher(){public void beforeTextChanged(CharSequence s,int st,int c,int a){} public void onTextChanged(CharSequence s,int st,int before,int count){fillList();}public void afterTextChanged(Editable e){}});
        fillList();
    }
    private void fillList(){if(list==null||search==null)return;list.removeAllViews();List<SongStore.Song> songs=store.list();if(sortMode==1)Collections.sort(songs,(a,b)->a.title().compareToIgnoreCase(b.title()));else if(sortMode==2)Collections.sort(songs,(a,b)->a.artist().compareToIgnoreCase(b.artist()));String q=search.getText().toString().trim().toLowerCase(Locale.ROOT);int shown=0;
        for(SongStore.Song song:songs){boolean favorite=prefs.getBoolean("fav-"+song.id(),false);if(onlyFavorites&&!favorite)continue;if(!(song.title()+" "+song.artist()).toLowerCase(Locale.ROOT).contains(q))continue;shown++;
            LinearLayout card=row();card.setPadding(dp(12),dp(9),dp(5),dp(9));card.setBackgroundTintList(android.content.res.ColorStateList.valueOf(PANEL));card.setBackgroundColor(PANEL);
            LinearLayout description=column();TextView title=text(song.title(),17,TEXT);title.setTypeface(null,android.graphics.Typeface.BOLD);description.addView(title);int rank=song.chart.optInt("rank",0);description.addView(text((rank>0?"Possible #"+rank+" match  ·  ":"")+song.artist()+"  ·  READY",12,MUTED));card.addView(description,new LinearLayout.LayoutParams(0,-2,1));description.setOnClickListener(v->startSong(song));card.setOnClickListener(v->startSong(song));
            Button star=button(favorite?"♥":"♡");star.setTextColor(ACCENT);card.addView(star,new LinearLayout.LayoutParams(dp(52),dp(46)));star.setOnClickListener(v->{prefs.edit().putBoolean("fav-"+song.id(),!favorite).apply();fillList();});
            LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,-2);p.setMargins(0,dp(8),0,0);list.addView(card,p);
        }
        if(!onlyFavorites && catalog!=null){ArrayList<org.json.JSONObject> unavailable=new ArrayList<>();for(int i=0;i<catalog.length();i++){org.json.JSONObject e=catalog.optJSONObject(i);if(e!=null&&(e.optString("title")+" "+e.optString("artist")).toLowerCase(Locale.ROOT).contains(q))unavailable.add(e);}
            if(sortMode==1)Collections.sort(unavailable,(a,b)->a.optString("title").compareToIgnoreCase(b.optString("title")));else if(sortMode==2)Collections.sort(unavailable,(a,b)->a.optString("artist").compareToIgnoreCase(b.optString("artist")));
            if(!unavailable.isEmpty()){TextView heading=text("TOP 100 · NOT INSTALLED",11,MUTED);heading.setPadding(0,dp(24),0,dp(6));list.addView(heading);}
            for(org.json.JSONObject e:unavailable){shown++;TextView item=text("#"+e.optInt("rank")+"  "+e.optString("title")+"\n      "+e.optString("artist")+"  ·  NOT INSTALLED",14,MUTED);item.setPadding(dp(8),dp(12),dp(8),dp(12));list.addView(item);item.setOnClickListener(v->new AlertDialog.Builder(this).setTitle(e.optString("title")).setMessage("This recording has not been installed. Import a matching, prepared song pack to play it offline.").setPositiveButton("OK",null).show());}}
        status.setText(importingStarter?"Preparing the included songs…":songs.size()+" ready offline  ·  Tap a song to play");if(shown==0){TextView empty=text("No songs found. Import a prepared pack to add music.",15,MUTED);empty.setPadding(0,dp(22),0,0);list.addView(empty);}
    }
    private void pickPack(){Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.setType("application/zip");i.addCategory(Intent.CATEGORY_OPENABLE);try{startActivityForResult(i,PICK_PACK);}catch(Exception e){toast("No file picker available");}}
    @Override protected void onActivityResult(int request,int result,Intent data){super.onActivityResult(request,result,data);if(request!=PICK_PACK||result!=RESULT_OK||data==null)return;Uri uri=data.getData();toast("Importing pack…");new Thread(()->{try(InputStream in=getContentResolver().openInputStream(uri)){if(in==null)throw new IOException("Cannot open pack");int n=store.importZip(in,getCacheDir());runOnUiThread(()->{showLibrary();toast(n+" songs imported");});}catch(Exception e){runOnUiThread(()->{showLibrary();new AlertDialog.Builder(this).setTitle("Import report").setMessage(e.getMessage()).setPositiveButton("OK",null).show();});}}).start();}
    private void cancelDownload(){downloadCancelled=true;downloadGeneration++;HttpURLConnection c=downloadConnection;if(c!=null)c.disconnect();downloadConnection=null;Thread t=downloadThread;if(t!=null)t.interrupt();if(downloadDialog!=null){downloadDialog.dismiss();downloadDialog=null;}}
    private void downloadPack(){
        if(downloadDialog!=null)return;if(downloadThread!=null){toast("Previous download is stopping. Please wait.");return;}
        downloadCancelled=false;final int generation=++downloadGeneration;
        downloadDialog=new ProgressDialog(this);downloadDialog.setTitle("Downloading songs");downloadDialog.setMessage("Connecting to the project release…");downloadDialog.setProgressStyle(ProgressDialog.STYLE_HORIZONTAL);downloadDialog.setMax(100);downloadDialog.setIndeterminate(true);downloadDialog.setButton(DialogInterface.BUTTON_NEGATIVE,"Cancel",(dialog,which)->cancelDownload());downloadDialog.setOnCancelListener(d->cancelDownload());downloadDialog.show();
        Thread worker=new Thread(()->{File temp=null;HttpURLConnection conn=null;try {
            URL url=new URL(PACK_URL);int redirects=0;
            while(true){if(downloadCancelled)throw new InterruptedIOException("Cancelled");if(!PackDownloadPolicy.allowed(url))throw new IOException("Unexpected download address");
                conn=(HttpURLConnection)url.openConnection();downloadConnection=conn;conn.setInstanceFollowRedirects(false);conn.setConnectTimeout(15000);conn.setReadTimeout(20000);conn.setRequestProperty("Accept","application/octet-stream");conn.setRequestProperty("Accept-Encoding","identity");conn.setRequestProperty("User-Agent","Pulsefall-Android");int code=conn.getResponseCode();
                if(code>=300&&code<400){String location=conn.getHeaderField("Location");conn.disconnect();downloadConnection=null;url=PackDownloadPolicy.redirect(url,location,++redirects);continue;}
                PackDownloadPolicy.checkStatus(code);break;
            }
            long length=conn.getContentLengthLong();PackDownloadPolicy.checkSize(length);temp=File.createTempFile("download-",".zip",getCacheDir());
            try(InputStream in=new BufferedInputStream(conn.getInputStream());OutputStream out=new BufferedOutputStream(new FileOutputStream(temp))){byte[] bytes=new byte[32768];long total=0;int n,last=-1;while((n=in.read(bytes))!=-1){if(downloadCancelled)throw new InterruptedIOException("Cancelled");total+=n;PackDownloadPolicy.checkSize(total);out.write(bytes,0,n);if(length>0){int percent=(int)Math.min(100,total*100/length);if(percent!=last){last=percent;final int progress=percent;runOnUiThread(()->{if(generation==downloadGeneration&&downloadDialog!=null){downloadDialog.setIndeterminate(false);downloadDialog.setProgress(progress);}});}}}if(length>0&&total!=length)throw new IOException("Incomplete download");}
            if(downloadCancelled)throw new InterruptedIOException("Cancelled");runOnUiThread(()->{if(generation==downloadGeneration&&downloadDialog!=null){downloadDialog.setIndeterminate(true);downloadDialog.setMessage("Checking and importing songs…");}});
            int count;try(InputStream in=new FileInputStream(temp)){count=store.importZip(in,getCacheDir());}if(downloadCancelled)return;
            runOnUiThread(()->{if(generation!=downloadGeneration||isFinishing()||isDestroyed())return;cancelDownload();if(!inGame)showLibrary();toast(count+" songs ready offline");});
        } catch(Exception e){if(!downloadCancelled)runOnUiThread(()->{if(generation!=downloadGeneration||isFinishing()||isDestroyed())return;cancelDownload();new AlertDialog.Builder(this).setTitle("Download failed").setMessage(e.getMessage()==null?"Check your connection and try again.":e.getMessage()).setPositiveButton("OK",null).show();});}
        finally{if(conn!=null)conn.disconnect();if(downloadConnection==conn)downloadConnection=null;if(downloadThread==Thread.currentThread())downloadThread=null;if(temp!=null)temp.delete();}},"music-pack-download");downloadThread=worker;worker.start();
    }
    private String routeKey(){return prefs.getString("active-output","speaker");}
    private void settings(){String[] labels={"Speaker","Wired headphones","Bluetooth"};String[] keys={"speaker","wired","bluetooth"};new AlertDialog.Builder(this).setTitle("Choose output preset").setItems(labels,(d,i)->{prefs.edit().putString("active-output",keys[i]).apply();editOffset(keys[i]);}).show();}
    private void editOffset(String route){int offset=prefs.getInt("offset-"+route,0);LinearLayout box=column();box.setPadding(dp(24),0,dp(24),0);TextView intro=text("Timing offset for the selected "+route+" preset (milliseconds). Positive values move notes earlier; negative values later. Select the preset again when changing outputs.",14,TEXT);box.addView(intro);EditText field=new EditText(this);field.setInputType(android.text.InputType.TYPE_CLASS_NUMBER|android.text.InputType.TYPE_NUMBER_FLAG_SIGNED);field.setText(""+offset);box.addView(field);new AlertDialog.Builder(this).setTitle("Timing settings").setView(box).setPositiveButton("Save",(d,w)->{try{int n=Integer.parseInt(field.getText().toString());prefs.edit().putInt("offset-"+route,Math.max(-500,Math.min(500,n))).apply();}catch(Exception ignored){toast("Enter a whole number");}}).setNeutralButton("Calibrate",(d,w)->calibrate(route)).setNegativeButton("Cancel",null).show();}
    private void calibrate(String route){final ArrayList<Long> errors=new ArrayList<>();final long[] target={0};final boolean[] active={true};ToneGenerator tone=new ToneGenerator(AudioManager.STREAM_MUSIC,70);
        LinearLayout box=column();box.setPadding(dp(20),dp(12),dp(20),0);TextView info=text("Tap with each click. Use at least four taps. This is an estimate; fine-tune the offset by ear.",15,TEXT);box.addView(info);Button tap=button("TAP TO THE CLICK");box.addView(tap,new LinearLayout.LayoutParams(-1,dp(80)));
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle("Calibrate · "+route).setView(box).setPositiveButton("Save",(d,w)->{if(errors.size()<4){toast("At least four taps are needed");return;}Collections.sort(errors);int median=errors.get(errors.size()/2).intValue();prefs.edit().putInt("offset-"+route,Math.max(-500,Math.min(500,-median))).apply();toast("Offset saved");}).setNegativeButton("Cancel",null).create();dialog.setOnDismissListener(d->{active[0]=false;tone.release();});
        tap.setOnClickListener(v->{long now=SystemClock.uptimeMillis();long e=now-target[0];while(e>500)e-=1000;while(e< -500)e+=1000;if(target[0]!=0){errors.add(e);info.setText(errors.size()+" taps captured. Keep tapping or save.");}});dialog.show();
        Runnable tick=new Runnable(){public void run(){if(!active[0])return;target[0]=SystemClock.uptimeMillis();tone.startTone(ToneGenerator.TONE_PROP_BEEP,40);handler.postDelayed(this,1000);}};handler.postDelayed(tick,500);
    }
    private void startSong(SongStore.Song song){current=song;inGame=true;int gen=++screenGeneration;base();TextView loading=text("Preparing audio…",22,TEXT);loading.setPadding(0,dp(40),0,0);root.addView(loading);TextView detail=text("Checking audio and preparing playback",14,MUTED);root.addView(detail);
        new Thread(()->{try{AudioClock prepared=AudioClock.decodeCached(song.audio,getCacheDir(),song.id());runOnUiThread(()->{if(gen!=screenGeneration||!inGame){prepared.close();return;}if(!foreground){prepared.close();inGame=false;needLibrary=true;return;}clock=prepared;try{if(!acquireFocus())throw new IOException("Audio focus is unavailable");clock.start();openGame(song);}catch(Exception e){clock.close();clock=null;inGame=false;new AlertDialog.Builder(this).setMessage("Audio output failed: "+e.getMessage()).setPositiveButton("OK",(d,w)->showLibrary()).show();}});}catch(Exception e){runOnUiThread(()->{if(gen!=screenGeneration)return;inGame=false;new AlertDialog.Builder(this).setTitle("Could not play this song").setMessage(e.getMessage()).setPositiveButton("OK",(d,w)->showLibrary()).show();});}}).start();
    }
    private void openGame(SongStore.Song song){org.json.JSONObject diffs=song.chart.optJSONObject("difficulties");org.json.JSONObject chart=diffs==null?null:diffs.optJSONObject(difficulty);final int offset=prefs.getInt("offset-"+routeKey(),0);
        game=new GameView(this,chart,new GameView.Timeline(){public long positionMs(){return clock==null?0:Math.max(0,clock.positionMs()+offset);}public long positionAtUptimeMs(long eventUptime,long finishObservedUptime){return clock==null?0:Math.max(0,clock.positionAtUptimeMs(eventUptime)+offset);}public long durationMs(){return clock==null?0:Math.max(1,clock.durationMs()+offset);}public boolean isPlaying(){return clock!=null&&clock.isPlaying();}},new GameView.Callbacks(){public void onFinished(int score,int hits,int total){finishSong(song,score,hits,total);}public void onRetry(){retry();}public void onPause(){pauseGame();}});setContentView(game);
    }
    private void finishSong(SongStore.Song song,int score,int hits,int total){inGame=false;if(clock!=null){clock.close();clock=null;}releaseFocus();String key="best-"+song.id()+"-"+difficulty;int best=Math.max(score,prefs.getInt(key,0));prefs.edit().putInt(key,best).apply();base();TextView done=text("ROUND COMPLETE",13,ACCENT);root.addView(done);TextView title=text(song.title(),27,TEXT);title.setTypeface(null,android.graphics.Typeface.BOLD);root.addView(title);TextView stats=text(score+" points\n"+(total==0?0:Math.round(score/(10f*total)))+"% accuracy\n"+(total==0?0:Math.round(100f*hits/total))+"% hit rate\nBest  "+best,21,TEXT);stats.setPadding(0,dp(25),0,dp(25));root.addView(stats);Button retry=button("Play again");root.addView(retry);retry.setOnClickListener(v->startSong(song));Button library=button("Back to library");root.addView(library);library.setOnClickListener(v->showLibrary());}
    private void retry(){SongStore.Song s=current;if(clock!=null){clock.close();clock=null;}releaseFocus();startSong(s);}
    private void pauseGame(){if(!inGame||clock==null||!clock.isPlaying())return;game.suspendInputs();clock.pause();showPauseDialog();}
    private void showPauseDialog(){if(pauseDialog!=null&&pauseDialog.isShowing())return;pauseDialog=new AlertDialog.Builder(this).setTitle("Paused").setMessage("Take your time.").setCancelable(false).setPositiveButton("Resume",(d,w)->countIn()).setNeutralButton("Retry",(d,w)->retry()).setNegativeButton("Library",(d,w)->{clock.close();clock=null;releaseFocus();showLibrary();}).create();pauseDialog.show();}
    private void countIn(){if(clock==null)return;final int generation=++countGeneration;countdown=new PopupWindow(this);TextView count=text("3",48,TEXT);count.setGravity(Gravity.CENTER);count.setBackgroundColor(0xdd0a0d1e);countdown.setContentView(count);countdown.setWidth(-1);countdown.setHeight(-1);countdown.showAtLocation(game,Gravity.CENTER,0,0);for(int i=1;i<=3;i++){final int x=i;handler.postDelayed(()->{if(generation!=countGeneration)return;if(!inGame||clock==null){if(countdown!=null)countdown.dismiss();return;}if(x==3){countdown.dismiss();countdown=null;if(acquireFocus()){clock.resume();game.invalidate();}else{toast("Audio is in use by another app");showPauseDialog();}}else count.setText(""+(3-x));},i*700L);}}
    @Override protected void onPause(){foreground=false;super.onPause();if(countdown!=null){countGeneration++;countdown.dismiss();countdown=null;needPausePrompt=true;}if(inGame && clock!=null&&clock.isPlaying())pauseGame();}
    @Override protected void onResume(){super.onResume();foreground=true;if(needLibrary){needLibrary=false;showLibrary();}if(needPausePrompt){needPausePrompt=false;handler.post(()->{if(inGame&&clock!=null&&!clock.isPlaying())showPauseDialog();});}}
    @Override protected void onDestroy(){cancelDownload();releaseFocus();screenGeneration++;if(clock!=null){clock.close();clock=null;}super.onDestroy();}
    @Override public void onBackPressed(){if(inGame && clock!=null){pauseGame();}else if(inGame){screenGeneration++;showLibrary();}else super.onBackPressed();}
    private void toast(String msg){Toast.makeText(this,msg,Toast.LENGTH_LONG).show();}
}

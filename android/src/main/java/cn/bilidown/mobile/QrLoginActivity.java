package cn.bilidown.mobile;

import android.app.Activity;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.*;
import android.provider.MediaStore;
import android.view.*;
import android.webkit.CookieManager;
import android.widget.*;
import java.io.*;
import java.util.concurrent.*;

public final class QrLoginActivity extends Activity {
    private LoginSheet sheet;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newFixedThreadPool(2);
    private final Runnable check=this::poll;
    private TextView status,save,refresh;
    private ImageView code;
    private QrLogin.Ticket ticket;
    private int generation,errors;
    private boolean foreground,polling,committing,saving;
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private TextView label(String value,int size,int color,boolean bold){
        TextView t=new TextView(this);
        t.setText(value);t.setTextColor(color);t.setTextSize(size);
        if(bold)t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setGravity(Gravity.CENTER);
        return t;
    }
    private TextView button(String value,boolean primary,View.OnClickListener listener){
        TextView v=label(value,15,primary?Color.WHITE:sheet.accent,true);
        GradientDrawable bg=new GradientDrawable();
        bg.setColor(primary?sheet.brand:sheet.pale);bg.setCornerRadius(dp(4));
        v.setBackground(bg);v.setOnClickListener(listener);v.setFocusable(true);
        return v;
    }
    private void add(LinearLayout parent,View child,int height,int gap){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,height<0?-2:dp(height));
        p.topMargin=dp(gap);parent.addView(child,p);
    }
    @Override public void onCreate(Bundle state){
        super.onCreate(state);
        sheet=new LoginSheet(this,0,()->committing);
        LinearLayout panel=sheet.panel;
        code=new ImageView(this);code.setScaleType(ImageView.ScaleType.FIT_CENTER);
        code.setContentDescription("哔哩哔哩登录二维码");code.setBackgroundColor(Color.WHITE);
        int side=Math.min(dp(215),getResources().getDisplayMetrics().widthPixels-dp(80));
        LinearLayout.LayoutParams square=new LinearLayout.LayoutParams(side,side);
        square.topMargin=dp(12);panel.addView(code,square);
        status=label("",15,sheet.accent,true);add(panel,status,38,0);
        LinearLayout row=new LinearLayout(this);
        save=button("保存二维码",true,v->saveImage());
        refresh=button("刷新二维码",false,v->generate());
        row.addView(save,new LinearLayout.LayoutParams(0,-1,1));
        LinearLayout.LayoutParams right=new LinearLayout.LayoutParams(0,-1,1);
        right.leftMargin=dp(10);row.addView(refresh,right);add(panel,row,45,5);
        TextView launch=button("打开哔哩哔哩",false,v->openBili());
        launch.setBackgroundColor(Color.TRANSPARENT);add(panel,launch,40,6);
        sheet.note("在本机保存二维码或截图，在哔哩哔哩「扫一扫」里从相册选图，确认后返回。请勿转发登录码。");
        generate();
    }
    private void openBili(){
        Intent intent=getPackageManager().getLaunchIntentForPackage("tv.danmaku.bili");
        try{
            if(intent!=null){startActivity(intent);return;}
        }catch(ActivityNotFoundException|SecurityException ignored){}
        message("未找到哔哩哔哩，请手动打开或改用短信登录");
    }
    private void message(String value){Toast.makeText(this,value,Toast.LENGTH_SHORT).show();}
    private void enabled(TextView t,boolean on){t.setEnabled(on);t.setAlpha(on?1f:.45f);}
    private boolean current(int id){return id==generation&&!isDestroyed()&&!isFinishing();}
    private void clear(){
        ui.removeCallbacks(check);generation++;polling=false;errors=0;
        ticket=null;code.setImageDrawable(null);enabled(save,false);
    }
    private void generate(){
        if(committing)return;
        clear();enabled(refresh,false);status.setText("正在获取二维码…");
        final int id=generation;
        worker.execute(()->{
            try{
                QrLogin.Ticket next=QrLogin.generate();
                ui.post(()->{
                    if(!current(id))return;
                    ticket=next;code.setImageBitmap(ticket.image);
                    enabled(save,!saving);enabled(refresh,true);
                    status.setText("等待扫码");schedule(1800);
                });
            }catch(Exception e){
                ui.post(()->{
                    if(!current(id))return;
                    enabled(refresh,true);
                    String reason=e instanceof BiliApi.Problem?e.getMessage():"无法获取二维码，请刷新或改用短信登录";
                    status.setText(reason);
                    Diagnostics.add(this,"扫码登录 · "+reason+" · "+e.getClass().getSimpleName());
                });
            }
        });
    }
    private void schedule(int delay){
        ui.removeCallbacks(check);
        if(foreground&&ticket!=null&&!polling&&!committing)ui.postDelayed(check,delay);
    }
    private void poll(){
        if(!foreground||ticket==null||polling||committing)return;
        final int id=generation;
        final String key=ticket.key;
        polling=true;
        worker.execute(()->{
            try{
                QrLogin.Status result=QrLogin.poll(key);
                ui.post(()->{
                    if(!current(id))return;
                    polling=false;errors=0;
                    switch(result.code){
                        case QrLogin.WAIT:status.setText("等待扫码");break;
                        case QrLogin.SCANNED:status.setText("已扫码，请在哔哩哔哩确认登录");break;
                        case QrLogin.EXPIRED:clear();status.setText("二维码已失效，请刷新");return;
                        case QrLogin.SUCCESS:commit(result);return;
                        default:clear();status.setText("登录未完成，请刷新二维码");return;
                    }
                    schedule(2000);
                });
            }catch(Exception e){
                ui.post(()->{
                    if(!current(id))return;
                    polling=false;
                    if(++errors>=4){clear();status.setText("检查登录失败，请刷新或改用短信登录");return;}
                    status.setText("网络暂时不可用，正在重试…");schedule(2500*errors);
                });
            }
        });
    }
    private void commit(QrLogin.Status result){
        clear();committing=true;enabled(refresh,false);
        status.setText("正在保存登录状态…");
        CookieManager jar=CookieManager.getInstance();
        int[] remaining={result.cookies.size()};
        boolean[] accepted={false};
        for(String header:result.cookies){
            boolean session=header.trim().regionMatches(true,0,"SESSDATA=",0,9);
            jar.setCookie(QrLogin.ORIGIN+"/",header,ok->{
                if(session&&ok)accepted[0]=true;
                if(--remaining[0]!=0 || isDestroyed() || isFinishing())return;
                if(!accepted[0]){
                    committing=false;enabled(refresh,true);
                    status.setText("未能保存登录状态，请重试");return;
                }
                worker.execute(()->{
                    try{jar.flush();}finally{
                        ui.post(()->{if(!isDestroyed()){message("已确认登录");finish();}});
                    }
                });
            });
        }
    }
    private void saveImage(){
        if(ticket==null||saving)return;
        final Bitmap image=ticket.image;
        saving=true;enabled(save,false);
        worker.execute(()->{
            ContentResolver resolver=getContentResolver();
            Uri target=null;
            boolean saved=false;
            try{
                ContentValues meta=new ContentValues();
                meta.put(MediaStore.Images.Media.DISPLAY_NAME,"BiliLogin-"+System.currentTimeMillis()+".png");
                meta.put(MediaStore.Images.Media.MIME_TYPE,"image/png");
                meta.put(MediaStore.Images.Media.RELATIVE_PATH,"Pictures/BiliDown");
                meta.put(MediaStore.Images.Media.IS_PENDING,1);
                target=resolver.insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI,meta);
                if(target==null)throw new IOException();
                try(OutputStream out=resolver.openOutputStream(target,"w")){
                    if(out==null||!image.compress(Bitmap.CompressFormat.PNG,100,out))throw new IOException();
                }
                meta.clear();meta.put(MediaStore.Images.Media.IS_PENDING,0);
                saved=resolver.update(target,meta,null,null)==1;
            }catch(Exception ignored){}
            finally{
                if(!saved&&target!=null)try{resolver.delete(target,null,null);}catch(RuntimeException ignored){}
                final boolean ok=saved;
                ui.post(()->{
                    if(isFinishing()||isDestroyed())return;
                    saving=false;enabled(save,ticket!=null);
                    message(ok?"二维码已保存到相册，确认后请删除":"保存失败，可直接截屏");
                });
            }
        });
    }
    @Override protected void onStart(){super.onStart();foreground=true;schedule(0);}
    @Override protected void onStop(){foreground=false;ui.removeCallbacks(check);super.onStop();}
    @Override protected void onDestroy(){generation++;ui.removeCallbacksAndMessages(null);worker.shutdownNow();super.onDestroy();}
}

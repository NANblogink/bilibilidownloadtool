package cn.bilidown.mobile.test;

import android.app.*;
import android.os.*;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.BitmapDrawable;
import android.view.*;
import android.widget.*;
import java.io.*;
import java.net.*;
import org.json.*;

public class PreviewCheck extends Instrumentation {
    private static final String ROOT="https://test.hdslb.com/";
    private static final String[] NAMES={"开心","比心","加油","期待","惊讶","点赞","酷","鼓掌","收到","晚安","庆祝","微笑"};
    private static byte[] picture(String path){
        boolean tall=path.equals("/portrait");
        Bitmap b=Bitmap.createBitmap(tall?180:160,tall?320:160,Bitmap.Config.ARGB_8888);
        Canvas canvas=new Canvas(b);Paint p=new Paint(Paint.ANTI_ALIAS_FLAG);
        if(tall){
            canvas.drawColor(0xff244781);p.setColor(0xfff9bd50);canvas.drawCircle(90,105,45,p);
            p.setColor(0xff7abdc8);canvas.drawCircle(5,320,175,p);
            p.setColor(0xff269485);canvas.drawCircle(170,315,138,p);
            p.setColor(Color.WHITE);p.setStrokeWidth(8);p.setStyle(Paint.Style.STROKE);canvas.drawRect(7,7,173,313,p);
        }else{
            String[] emoji={"😄","😍","💪","🤩","😮","👍","😎","👏","👌","🌙","🎉","🙂"};
            p.setTextSize(112);p.setTextAlign(Paint.Align.CENTER);
            canvas.drawText(emoji[Integer.parseInt(path.substring(1))%12],80,121,p);
        }
        ByteArrayOutputStream stream=new ByteArrayOutputStream();b.compress(Bitmap.CompressFormat.PNG,100,stream);
        return stream.toByteArray();
    }
    private URLConnection fixture(URL u){
        return new HttpURLConnection(u){
            public boolean usingProxy(){return false;}
            public void disconnect(){}
            public void connect(){}
            public int getResponseCode(){return 200;}
            public InputStream getInputStream()throws IOException{
                if(u.getHost().equals("test.hdslb.com"))return new ByteArrayInputStream(picture(u.getPath()));
                try{
                    JSONObject data=new JSONObject();
                    if(u.getPath().endsWith("/view"))data.put("title","竖版封面预览").put("bvid","BV17x411w7KC")
                        .put("duration",90).put("pic",ROOT+"portrait").put("owner",new JSONObject().put("name","本地测试").put("mid",123456).put("face",ROOT+"1"))
                        .put("pages",new JSONArray().put(new JSONObject().put("cid",123)));
                    if(u.getPath().endsWith("playurl"))data.put("format","mp4").put("quality",64)
                        .put("durl",new JSONArray().put(new JSONObject().put("url","https://test.bilivideo.com/video.mp4").put("size",512)));
                    return new ByteArrayInputStream(new JSONObject().put("code",0).put("data",data).toString().getBytes("UTF-8"));
                }catch(Exception e){throw new IOException(e);}
            }
        };
    }
    public void onCreate(Bundle b){start();}
    private <T> T find(View v,Class<T> clazz){
        if(clazz.isInstance(v))return clazz.cast(v);
        if(v instanceof ViewGroup){
            ViewGroup g=(ViewGroup)v;
            for(int n=0;n<g.getChildCount();n++){T r=find(g.getChildAt(n),clazz);if(r!=null)return r;}
        }
        return null;
    }
    private <T> T waitList(Class<T> type){
        for(int i=0;i<60;i++){
            Object[] out={null};
            runOnMainSync(()->{
                for(View v:android.view.inspector.WindowInspector.getGlobalWindowViews()){
                    T list=find(v,type);if(list!=null&&((ViewGroup)list).getChildCount()>0)out[0]=list;
                }
            });
            if(out[0]!=null)return type.cast(out[0]);
            SystemClock.sleep(140);
        }
        throw new AssertionError("missing "+type);
    }
    private void capture(String name)throws Exception{
        SystemClock.sleep(850);
        Bitmap snap=getUiAutomation().takeScreenshot();
        try(FileOutputStream out=new FileOutputStream(new File(getTargetContext().getExternalFilesDir(null),name+".png"))){
            snap.compress(Bitmap.CompressFormat.PNG,100,out);
        }
    }
    private boolean hasLabel(View v,String label){
        if(v instanceof TextView && label.contentEquals(((TextView)v).getText()))return true;
        if(v instanceof ViewGroup){
            ViewGroup g=(ViewGroup)v;
            for(int i=0;i<g.getChildCount();i++)if(hasLabel(g.getChildAt(i),label))return true;
        }
        return false;
    }
    public void onStart(){
        Bundle b=new Bundle();
        try{
            URL.setURLStreamHandlerFactory(proto->!"https".equals(proto)?null:new URLStreamHandler(){
                protected URLConnection openConnection(URL u){return fixture(u);}
            });
            Activity a=startActivitySync(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT,"BV17x411w7KC")
                .setClassName(getTargetContext(),"cn.bilidown.mobile.MainActivity").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
            java.lang.reflect.Field poster=a.getClass().getDeclaredField("poster");poster.setAccessible(true);
            for(int i=0;i<40&&poster.get(a)==null;i++)SystemClock.sleep(150);
            capture("portrait");
            runOnMainSync(()->{
                View root=a.getWindow().getDecorView();
                for(String label:new String[]{"UP 主  本地测试","UID 123456","看投稿"})
                    if(!hasLabel(root,label))throw new AssertionError("missing "+label);
            });
            ImageView image=(ImageView)poster.get(a);
            if(image.getScaleType()!=ImageView.ScaleType.FIT_CENTER||!(image.getDrawable() instanceof BitmapDrawable)
                    ||image.getDrawable().getIntrinsicHeight()<=image.getDrawable().getIntrinsicWidth())throw new AssertionError("cover");
            JSONObject pack=new JSONObject().put("text","示例表情").put("url",ROOT+"1");
            JSONArray items=new JSONArray();
            for(int n=0;n<36;n++)items.put(new JSONObject().put("text",NAMES[n%12]).put("url",ROOT+n));
            pack.put("emote",items);
            java.lang.reflect.Method open=a.getClass().getDeclaredMethod("emojiPacks",JSONArray.class);open.setAccessible(true);
            runOnMainSync(()->{try{open.invoke(a,new JSONArray().put(pack));}catch(Exception e){throw new AssertionError(e);}});
            ListView packs=waitList(ListView.class);
            runOnMainSync(()->packs.performItemClick(packs.getChildAt(0),0,0));
            GridView grid=waitList(GridView.class);
            runOnMainSync(()->{grid.performItemClick(grid.getChildAt(0),0,0);grid.performItemClick(grid.getChildAt(2),2,2);});
            capture("stickers");
            runOnMainSync(()->grid.setSelection(30));
            SystemClock.sleep(1000);
            runOnMainSync(()->{
                for(int i=0;i<grid.getChildCount();i++){
                    ImageView cell=find(grid.getChildAt(i),ImageView.class);
                    if(!(cell.getDrawable() instanceof BitmapDrawable)
                            ||!cell.getTag().equals("thumb:"+ROOT+(grid.getFirstVisiblePosition()+i)))throw new AssertionError("cell mismatch");
                }
            });
            b.putString("result","PASS uploader and UID, portrait FIT_CENTER, pack picker, grid preview, recycle");
            finish(Activity.RESULT_OK,b);
        }catch(Throwable e){b.putString("error",android.util.Log.getStackTraceString(e));finish(Activity.RESULT_CANCELED,b);}
    }
}
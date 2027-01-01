package cn.bilidown.mobile;

import android.app.ActivityManager;
import android.content.Context;
import android.os.*;
import android.util.DisplayMetrics;
import android.view.WindowManager;
import com.arthenica.ffmpegkit.FFmpegKitConfig;
import org.json.*;
import java.util.*;
import java.text.SimpleDateFormat;

final class Diagnostics {
    static String version(Context c){
        try{return c.getPackageManager().getPackageInfo(c.getPackageName(),0).versionName;}
        catch(Exception ignored){return "未知版本";}
    }
    static String mask(String msg){
        return msg.replaceAll("(?is)(https?://|cookie|sessdata|bili_jct|token|authorization|access_key|password|refresh_key|content://).*","[已隐藏]");
    }
    static void add(Context ctx,String msg) {
        try {
            History.record(ctx,"logs",new JSONObject().put("line",new SimpleDateFormat("MM-dd HH:mm:ss",Locale.ROOT)
                    .format(new Date())+"  "+mask(msg)));
        }catch(Exception ignored){}
    }
    static List<String> lines(Context c){
        List<String> result=new ArrayList<>();
        JSONArray logs=History.read(c,"logs");
        for(int i=0;i<logs.length();i++){
            JSONObject item=logs.optJSONObject(i);
            if(item!=null&&!item.optString("line").isEmpty())result.add(mask(item.optString("line")));
        }
        return result;
    }
    static final class Usage {
        final String label,value;
        final int used;
        Usage(String name,long free,long total){
            label=name;
            used=total>0?(int)Math.round(100d*(total-free)/total):-1;
            value=total>0?String.format(Locale.ROOT,"可用 %.1f / %.1f GB",free/1e9,total/1e9):"暂时无法读取";
        }
    }
    final List<Usage> usage=new ArrayList<>();
    final Map<String,String> device=new LinkedHashMap<>(),media=new LinkedHashMap<>();
    final String time=new SimpleDateFormat("MM-dd HH:mm:ss",Locale.ROOT).format(new Date());

    // Called off the main thread. Keep device serials, paths and account data out of reports.
    Diagnostics(Context c){
        device.put("应用版本","B站视频解析  "+version(c));
        String brand=Build.MANUFACTURER,model=Build.MODEL;
        if(Build.UNKNOWN.equalsIgnoreCase(brand)||model.toLowerCase(Locale.ROOT).startsWith(brand.toLowerCase(Locale.ROOT)))brand="";
        device.put("设备型号",(brand+"  "+model).trim());
        device.put("操作系统","Android "+Build.VERSION.RELEASE+"  ·  API "+Build.VERSION.SDK_INT);
        String soc=Build.VERSION.SDK_INT>=31?Build.SOC_MODEL:Build.HARDWARE;
        if(soc==null||soc.isEmpty()||Build.UNKNOWN.equals(soc))soc=Build.HARDWARE;
        device.put("处理器",soc+"  ·  "+Runtime.getRuntime().availableProcessors()+" 核");
        if(Build.SUPPORTED_ABIS.length>0)device.put("架构",Build.SUPPORTED_ABIS[0]);
        try{
            android.view.Display display=c.getSystemService(WindowManager.class).getDefaultDisplay();
            DisplayMetrics m=new DisplayMetrics();display.getRealMetrics(m);
            device.put("屏幕",m.widthPixels+" × "+m.heightPixels+"  ·  "+Math.round(display.getRefreshRate())+" Hz");
        }catch(RuntimeException ignored){device.put("屏幕","无法读取");}
        ActivityManager am=c.getSystemService(ActivityManager.class);
        try{
            device.put("图形接口","OpenGL ES "+am.getDeviceConfigurationInfo().getGlEsVersion());
        }catch(RuntimeException ignored){device.put("图形接口","无法读取");}
        try{
            ActivityManager.MemoryInfo ram=new ActivityManager.MemoryInfo();am.getMemoryInfo(ram);
            usage.add(new Usage("运行内存",ram.availMem,ram.totalMem));
        }catch(RuntimeException ignored){usage.add(new Usage("运行内存",0,0));}
        try{
            StatFs disk=new StatFs(Environment.getExternalStorageDirectory().getAbsolutePath());
            usage.add(new Usage("手机存储",disk.getAvailableBytes(),disk.getTotalBytes()));
        }catch(RuntimeException ignored){usage.add(new Usage("手机存储",0,0));}
        try{media.put("FFmpeg",FFmpegKitConfig.getFFmpegVersion());}
        catch(LinkageError|RuntimeException ex){media.put("FFmpeg","组件不可用");}
        try{
            List<String> codecs=new ArrayList<>();
            for(String type:AndroidEncoder.supported())codecs.add(AndroidEncoder.label(type));
            media.put("可用编码",String.join("、",codecs));
        }catch(LinkageError|RuntimeException ex){media.put("可用编码","检测失败");}
        DownloadService service=DownloadService.active;
        media.put("任务状态",service==null?"空闲":(service.paused?"已暂停":"进行中")+"  ·  排队 "+service.pending.size());
    }
    String report(List<String> logs){
        StringBuilder result=new StringBuilder("系统信息  "+time+"\n");
        for(Usage u:usage)result.append(u.label+"  "+u.value+"\n");
        for(Map<String,String> m:Arrays.asList(device,media))
            for(Map.Entry<String,String> e:m.entrySet())result.append(e.getKey()+"  "+e.getValue()+"\n");
        if(logs!=null){
            result.append("\n诊断日志\n");
            if(logs.isEmpty())result.append("暂无记录\n");
            for(String line:logs)result.append(line).append('\n');
        }
        return result.toString();
    }
}

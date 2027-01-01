package cn.bilidown.mobile;

import android.app.*;
import android.content.*;
import android.content.res.ColorStateList;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.text.*;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import org.json.*;
import java.text.SimpleDateFormat;
import java.util.*;
import java.util.concurrent.*;

public final class MainActivity extends Activity {
    private int BLUE=0xff2164ec, INK=0xff152545, MUTED=0xff637592, WHITE=Color.WHITE;
    private int LIGHT=0xffebf2ff, FIELD=0xfff5f7fb;
    private static final int WRAP=-2, FULL=-1;
    private final Handler handler=new Handler(Looper.getMainLooper());
    private final ExecutorService network=Executors.newFixedThreadPool(3);
    private LinearLayout body, nav, inputPanel, result, recent, tasks;
    private ScrollView scroll;
    private EditText input;
    private TextView status, parseButton, downloadButton, qualityButton;
    private ProgressBar loading, progress;
    private ImageView poster;
    private JSONObject data, stream;
    private int part, generation, request;
    private boolean downloads, resumed;
    private DownloadService displayed;
    private TextView taskStatus,headerTitle;
    private String currentLink;
    private int dp(int v) { return Math.round(v*getResources().getDisplayMetrics().density); }
    private LinearLayout box(boolean horizontal) {
        LinearLayout l=new LinearLayout(this);
        l.setOrientation(horizontal?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
        l.setGravity(horizontal?Gravity.CENTER_VERTICAL:Gravity.CENTER_HORIZONTAL);
        return l;
    }
    private void put(LinearLayout parent,View child,int width,int height,int top,float weight) {
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(width>0?dp(width):width,height>0?dp(height):height,weight);
        p.topMargin=dp(top);
        parent.addView(child,p);
    }
    private void row(LinearLayout parent,View child,int top) { put(parent,child,FULL,WRAP,top,0); }
    private void gap(LinearLayout p,int width) { put(p,new Space(this),width,1,0,0); }
    private GradientDrawable shape(int color,int rad) {
        GradientDrawable bg=new GradientDrawable();
        bg.setColor(color);
        bg.setCornerRadius(dp(Math.min(rad,5)));
        return bg;
    }
    private Drawable tap(int color,int rad) {
        return new RippleDrawable(ColorStateList.valueOf(0x202060bf),shape(color,rad),shape(WHITE,rad));
    }
    private TextView text(String value,int sp,int color,boolean bold) {
        TextView t=new TextView(this);
        t.setText(value);t.setTextSize(sp);t.setTextColor(color);
        t.setGravity(Gravity.CENTER_VERTICAL);
        if(bold) t.setTypeface(Typeface.DEFAULT_BOLD);
        t.setIncludeFontPadding(false);
        t.setLineSpacing(dp(2),1);
        return t;
    }
    private Drawable glyph(int id,int color,int size) {
        Drawable d=getDrawable(id).mutate();
        d.setTint(color);
        d.setBounds(0,0,dp(size),dp(size));
        return d;
    }
    private TextView action(String title,int icon,int color,int bg,View.OnClickListener click) {
        TextView b=text(title,15,color,true);
        if(color==BLUE && WHITE!=Color.WHITE)b.setTextColor(0xffa7c6ff);
        b.setGravity(Gravity.CENTER); b.setBackground(tap(bg,14));
        b.setPadding(dp(12),0,dp(12),0);
        if(icon!=0) {
            b.setCompoundDrawables(glyph(icon,color,19),null,null,null);
            b.setCompoundDrawablePadding(dp(6));
        }
        b.setOnClickListener(click);
        return b;
    }
    private TextView primary(String label,int icon,View.OnClickListener click) {
        TextView t=action(label,0,Color.WHITE,BLUE,click);
        t.setTextSize(16);
        t.setTag(icon);
        buttonLabel(t,label);
        return t;
    }
    private void buttonLabel(TextView t,String label) {
        SpannableString text=new SpannableString("  "+label);
        text.setSpan(new android.text.style.ImageSpan(glyph((Integer)t.getTag(),Color.WHITE,18),
                android.text.style.ImageSpan.ALIGN_BOTTOM),0,1,Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        t.setText(text);
        t.setContentDescription(label);
    }
    private LinearLayout card() {
        LinearLayout l=box(false);
        l.setBackground(shape(WHITE,22));
        l.setElevation(dp(1)); l.setOutlineSpotShadowColor(0x44344d93);
        l.setOutlineAmbientShadowColor(0x44344d93);
        l.setPadding(dp(18),dp(17),dp(18),dp(18));
        return l;
    }
    private void toast(String t) { Toast.makeText(this,t,Toast.LENGTH_SHORT).show(); }
    private static final String AUTHOR="寒烟似雪（逸雨）";
    private static final String[] INFO_TABS={"作者信息","系统信息","诊断日志"};
    private InfoPanel infoPanel;
    private String pendingReport;

    private void copyText(String label,String value){
        getSystemService(android.content.ClipboardManager.class).setPrimaryClip(ClipData.newPlainText(label,value));
        if(Build.VERSION.SDK_INT<33)toast("已复制"+label);
    }
    private void showInfo(int index){
        hideKeyboard();
        if(infoPanel==null)infoPanel=new InfoPanel();
        infoPanel.show(index);
    }
    private final class InfoPanel {
        final Dialog dialog=new Dialog(MainActivity.this,android.R.style.Theme_Material_Light_NoActionBar);
        final LinearLayout tabs=box(true),content=box(false),footer=box(false);
        final ScrollView viewport=new ScrollView(MainActivity.this);
        int index,sequence;
        InfoPanel(){
            LinearLayout root=box(false);
            root.setBackgroundColor(pageBackground);
            int width=getResources().getConfiguration().screenWidthDp>620?600:FULL;
            LinearLayout bar=box(true);
            bar.setPadding(dp(6),dp(6),dp(14),dp(6));
            TextView back=action("",0,INK,0,v->dialog.dismiss());
            back.setCompoundDrawables(glyph(R.drawable.ic_back,INK,22),null,null,null);
            back.setContentDescription("返回");put(bar,back,48,48,0,0);
            put(bar,text("关于与支持",20,INK,true),0,WRAP,0,1);
            put(bar,text("v"+Diagnostics.version(MainActivity.this),14,MUTED,false),WRAP,WRAP,0,0);
            put(root,bar,width,WRAP,0,0);
            tabs.setPadding(dp(16),0,dp(16),0);
            put(root,tabs,width,WRAP,0,0);
            content.setPadding(dp(16),dp(14),dp(16),dp(26));
            viewport.addView(content);put(root,viewport,width,0,0,1);
            put(root,footer,width,WRAP,0,0);
            dialog.setContentView(root);
            dialog.setOnDismissListener(d->{sequence++;if(infoPanel==this)infoPanel=null;});
            Window w=dialog.getWindow();
            w.setStatusBarColor(pageBackground);w.setNavigationBarColor(pageBackground);
            w.getDecorView().setSystemUiVisibility(WHITE==Color.WHITE?
                    View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR:0);
        }
        void show(int selected){
            if(!dialog.isShowing())dialog.show();
            index=selected;
            int token=++sequence;
            footer.removeAllViews();tabs.removeAllViews();content.removeAllViews();viewport.scrollTo(0,0);
            for(int i=0;i<INFO_TABS.length;i++){
                int pos=i;boolean active=i==index;
                if(i>0)gap(tabs,6);
                TextView tab=action(INFO_TABS[i],0,active?Color.WHITE:INK,active?BLUE:WHITE,v->show(pos));
                tab.setSelected(active);tab.setPadding(dp(3),dp(9),dp(3),dp(9));tab.setMinHeight(dp(46));tab.setTextSize(14);
                put(tabs,tab,0,WRAP,0,1);
            }
            if(index==0){about();return;}
            row(content,text("正在读取本机信息…",14,MUTED,false),8);
            network.execute(()->{
                Diagnostics snapshot=new Diagnostics(MainActivity.this);
                List<String> logs=selected==2?Diagnostics.lines(MainActivity.this):null;
                handler.post(()->{
                    if(!dialog.isShowing()||token!=sequence||isDestroyed())return;
                    content.removeAllViews();
                    String report=snapshot.report(logs);
                    LinearLayout actions=box(true);
                    put(actions,text(snapshot.time+" 更新",12,MUTED,false),0,WRAP,0,1);
                    put(actions,action("刷新",0,BLUE,LIGHT,v->show(index)),WRAP,44,0,0);
                    row(content,actions,0);
                    if(selected==1)system(snapshot);
                    else logs(logs);
                    LinearLayout share=box(true);
                    put(share,action(selected==1?"复制系统信息":"复制报告",0,BLUE,LIGHT,
                            v->copyText(INFO_TABS[selected],report)),0,48,0,1);gap(share,10);
                    put(share,action("导出文件",0,Color.WHITE,BLUE,v->{
                        pendingReport=report;
                        try{
                            startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT)
                                .addCategory(Intent.CATEGORY_OPENABLE).setType("text/plain")
                                .putExtra(Intent.EXTRA_TITLE,"BiliDown-"+(selected==1?"system":"log")+"-"+
                                        new SimpleDateFormat("yyyyMMdd-HHmmss",Locale.ROOT).format(new Date())+".txt"),45);
                        }catch(ActivityNotFoundException ex){pendingReport=null;toast("无法打开文件选择器，请使用复制");}
                    }),0,48,0,1);
                    share.setPadding(dp(16),dp(8),dp(16),dp(12));row(footer,share,0);
                });
            });
        }
        LinearLayout section(String name){
            LinearLayout block=card();row(content,block,content.getChildCount()==0?0:12);
            row(block,text(name,17,INK,true),0);
            return block;
        }
        void detail(LinearLayout parent,String name,String value){
            LinearLayout pair=box(true);
            put(pair,text(name,14,MUTED,false),78,WRAP,0,0);
            TextView val=text(value,14,INK,false);val.setGravity(Gravity.END);
            put(pair,val,0,WRAP,0,1);row(parent,pair,12);
        }
        void details(String heading,Map<String,String> values){
            LinearLayout block=section(heading);
            for(Map.Entry<String,String> e:values.entrySet())detail(block,e.getKey(),e.getValue());
        }
        void system(Diagnostics snapshot){
            LinearLayout metrics=section("资源使用");
            for(Diagnostics.Usage u:snapshot.usage){
                detail(metrics,u.label,u.value);
                if(u.used<0)continue;
                ProgressBar bar=new ProgressBar(MainActivity.this,null,android.R.attr.progressBarStyleHorizontal);
                bar.setProgressBackgroundTintList(ColorStateList.valueOf(LIGHT));
                bar.setProgressTintList(ColorStateList.valueOf(BLUE));bar.setProgress(u.used);
                bar.setContentDescription(u.label+"已用 "+u.used+"%");put(metrics,bar,FULL,8,6,0);
            }
            details("设备与系统",snapshot.device);details("视频处理",snapshot.media);
        }
        void logs(List<String> lines){
            LinearLayout block=section("最近记录  ·  "+lines.size());
            row(block,text("报告包含系统信息和最近的日志（最多 12 条）。不会自动上传，分享前请检查内容。",13,MUTED,false),8);
            if(lines.isEmpty()){
                row(block,text("暂无日志",16,INK,true),22);
                row(block,text("如果遇到问题，请重试刚才的操作，再点上方「刷新」。",14,MUTED,false),6);
            }
            for(String line:lines){
                TextView entry=text(line,14,INK,false);
                entry.setTextIsSelectable(true);entry.setBackground(shape(FIELD,4));
                entry.setPadding(dp(10),dp(10),dp(10),dp(10));row(block,entry,10);
            }
        }
        void contact(LinearLayout parent,String label,String number){
            LinearLayout line=box(true);line.setBackground(tap(FIELD,4));
            line.setPadding(dp(12),0,dp(12),0);line.setMinimumHeight(dp(48));
            put(line,text(label,13,MUTED,false),74,WRAP,0,0);
            put(line,text(number,15,INK,true),0,WRAP,0,1);
            put(line,text("复制",14,WHITE==Color.WHITE?BLUE:0xffa7c6ff,true),WRAP,WRAP,0,0);
            line.setOnClickListener(v->copyText(label,number));row(parent,line,8);
        }
        void link(LinearLayout parent,String label,String url){
            put(parent,option(label,v->{
                try{startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(url)));}
                catch(ActivityNotFoundException ex){copyText("链接",url);toast("没有可打开的应用，已复制链接");}
            }),FULL,48,8,0);
        }
        void about(){
            LinearLayout brand=card();row(content,brand,0);
            LinearLayout line=box(true);ImageView logo=new ImageView(MainActivity.this);
            logo.setImageResource(R.drawable.logo);put(line,logo,52,52,0,0);gap(line,13);
            LinearLayout bio=box(false);
            row(bio,text("B站视频解析",19,INK,true),0);
            row(bio,text("作者  "+AUTHOR,14,MUTED,false),4);
            put(line,bio,0,WRAP,0,1);row(brand,line,0);
            link(brand,"B站主页  ·  不会玩python的man","https://space.bilibili.com/3546841002019157");
            LinearLayout group=section("联系与交流");
            contact(group,"作者 QQ","2273962061");contact(group,"作者 QQ","3241417097");contact(group,"交流 QQ 群","714822491");
            LinearLayout project=section("项目与反馈");
            String repo="https://github.com/NANblogink/bilibilidownloadtool";
            link(project,"官方网站  ·  www.bilidown.cn","http://www.bilidown.cn");
            link(project,"GitHub 源码",repo);
            link(project,"问题反馈  ·  GitHub Issues",repo+"/issues");
            LinearLayout help=section("使用说明");
            row(help,text("粘贴链接或从 B 站分享，解析后选择分 P、画质与下载内容。批量链接每行一条。",14,INK,false),10);
            row(help,text("在「工具」里打开 UP 主空间、直播间或处理本地视频。在「我的」中登录、切换主题或导出诊断记录。",14,INK,false),10);
            row(help,text("仅保存你有权下载的内容。清晰度与字幕取决于账号和视频实际提供的资源。",13,MUTED,false),10);
        }
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        rikka.shizuku.Shizuku.addRequestPermissionResultListener(permissionResult);
        // A launcher re-entry can create another MainActivity above the pending QR screen.
        if(state==null && !isTaskRoot() && Intent.ACTION_MAIN.equals(getIntent().getAction())
                && getIntent().hasCategory(Intent.CATEGORY_LAUNCHER)){
            finish();return;
        }
        prefs=getSharedPreferences("local",0);
        int theme=prefs.getInt("theme",0);
        boolean custom=theme==4;
        if(custom)pageBackground=prefs.getInt("packBg",pageBackground);
        boolean dark=theme==1||Color.luminance(pageBackground)<0.3f;
        if(dark){BLUE=0xff467dff;INK=0xffedf2ff;MUTED=0xffa8b9d6;WHITE=0xff1c283b;LIGHT=0xff273959;FIELD=0xff111c2d;
            getWindow().setStatusBarColor(FIELD);getWindow().setNavigationBarColor(WHITE);
            getWindow().getDecorView().setSystemUiVisibility(0);}
        if(theme==2){BLUE=0xffc5366b;LIGHT=0xffffedf5;}
        if(theme==3){BLUE=0xff007e76;LIGHT=0xffe0f7f4;}
        if(custom){
            BLUE=prefs.getInt("packBrand",BLUE);
            LIGHT=android.graphics.Color.argb(255,(Color.red(BLUE)+Color.red(WHITE)*7)/8,
                    (Color.green(BLUE)+Color.green(WHITE)*7)/8,(Color.blue(BLUE)+Color.blue(WHITE)*7)/8);
            FIELD=pageBackground;
        }else if(dark)pageBackground=FIELD;
        rail=prefs.getBoolean("rail",false)&&getResources().getConfiguration().screenWidthDp>=520;
        BiliApi.proxy=prefs.getString("proxy","");
        LinearLayout root=box(false);
        root.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
                new int[]{dark?pageBackground:LIGHT,pageBackground,pageBackground}));
        if(rail){
            LinearLayout frame=box(true);setContentView(frame);
            nav=box(false);nav.setBackgroundColor(WHITE);
            put(frame,nav,75,FULL,0,0);put(frame,root,0,FULL,0,1);
        }else setContentView(root);
        int w=getResources().getConfiguration().screenWidthDp>(rail?705:620)?600:FULL;
        LinearLayout header=box(true);
        header.setPadding(dp(19),dp(9),dp(10),dp(9));
        ImageView logo=new ImageView(this); logo.setImageResource(R.drawable.logo);
        put(header,logo,36,36,0,0);gap(header,9);
        LinearLayout branding=box(false);
        headerTitle=text("B站视频解析",20,INK,true);row(branding,headerTitle,0);
        row(branding,text("v"+Diagnostics.version(this)+"  ·  作者 "+AUTHOR,12,MUTED,false),2);
        branding.setOnClickListener(v->showInfo(0));
        put(header,branding,0,WRAP,0,1);
        TextView help=action("",0,INK,0,v->showInfo(0));
        help.setCompoundDrawables(glyph(R.drawable.ic_info,MUTED,22),null,null,null);
        help.setContentDescription("作者、系统信息与使用说明");
        put(header,help,46,46,0,0);put(root,header,w,WRAP,0,0);
        scroll=new ScrollView(this);
        scroll.setVerticalScrollBarEnabled(false);
        body=box(false);body.setPadding(dp(17),dp(12),dp(17),dp(24));
        scroll.addView(body);
        put(root,scroll,w,0,0,1);
        inputPanel=card();
        LinearLayout caption=box(true);
        TextView label=text("视频链接",18,INK,true);
        put(caption,label,0,WRAP,0,1);
        TextView clear=action("清空",0,MUTED,0,v->{input.setText("");reset();});
        clear.setTextSize(14);
        put(caption,clear,WRAP,38,0,0);
        TextView paste=action("粘贴",R.drawable.ic_paste,BLUE,LIGHT,v->paste());
        paste.setTextSize(14);
        put(caption,paste,WRAP,38,0,0);
        row(inputPanel,caption,0);
        input=new EditText(this);
        input.setTextColor(INK);input.setTextSize(15);
        input.setHint("粘贴链接或分享文字，批量解析请每行一条");input.setTextColor(INK);
        input.setHintTextColor(0xff8191aa);
        input.setGravity(Gravity.TOP|Gravity.START);
        input.setInputType(InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_FLAG_MULTI_LINE|InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        input.setPadding(dp(14),dp(14),dp(14),dp(12));
        input.setFilters(new InputFilter[]{new InputFilter.LengthFilter(4096)});
        input.setBackground(shape(FIELD,14));
        input.setLineSpacing(dp(4),1);
        input.setMinLines(3);input.setMaxLines(5);
        input.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            public void onTextChanged(CharSequence s,int start,int before,int count){
                clear.setVisibility(s.length()==0?View.INVISIBLE:View.VISIBLE);
                if(result!=null) reset();
            }
            public void afterTextChanged(Editable e){}
        });
        clear.setVisibility(View.INVISIBLE);
        row(inputPanel,input,14);
        parseButton=primary("开始解析",R.drawable.ic_search,v->parse());
        put(inputPanel,parseButton,FULL,50,15,0);
        status=text("",14,0xffb33250,false);
        status.setVisibility(View.GONE);row(inputPanel,status,12);
        loading=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
        loading.setIndeterminate(true);loading.setVisibility(View.GONE);
        put(inputPanel,loading,FULL,5,10,0);
        row(body,inputPanel,0);
        result=box(false);row(body,result,0);
        quick=box(false);row(body,quick,14);
        LinearLayout shortcuts=card();row(quick,shortcuts,0);
        LinearLayout shortcutHeading=box(true);
        put(shortcutHeading,text("常用功能",16,INK,true),0,WRAP,0,1);
        TextView moreTools=action("全部功能",0,BLUE,0,v->navigation());
        moreTools.setTextSize(14);
        moreTools.setCompoundDrawables(null,null,glyph(R.drawable.ic_right,BLUE,15),null);
        moreTools.setPadding(dp(8),0,0,0);
        put(shortcutHeading,moreTools,WRAP,34,0,0);row(shortcuts,shortcutHeading,0);
        grid(shortcuts,new String[]{"批量链接","UP 主空间","收藏夹","视频工具"},new int[]{R.drawable.ic_batch,R.drawable.ic_person,R.drawable.ic_star,R.drawable.ic_video},new Runnable[]{this::batchInput,this::spaceInput,this::folders,this::videoTools});
        recent=box(false);row(body,recent,14);
        extras=box(false);row(body,extras,0);
        tasks=box(false);row(body,tasks,0);
        if(!rail){
            nav=box(true);nav.setBackgroundColor(WHITE);nav.setElevation(dp(8));
            put(root,nav,FULL,64,0,0);
        }
        logo.setOnClickListener(v->navigation());
        logo.setContentDescription("全部功能");
        history();
        if(state!=null) {
            try{if(state.containsKey("op"))local=new JSONObject(state.getString("op"));}catch(JSONException ignored){}
            input.setText(state.getString("text",""));
            page(state.getInt("screen",0));
            pendingReport=state.getString("report");
            if(state.containsKey("infoTab"))showInfo(state.getInt("infoTab"));
            String saved=state.getString("link");
            if(saved!=null) { input.setText(saved);parse();restoreSelection=state.getBooleanArray("selectedParts"); }
        } else receive(getIntent());
    }
    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if(local!=null)state.putString("op",local.toString());
        state.putString("text",input.getText().toString());
        state.putString("link",currentLink);
        if(data!=null&&chosenParts!=null)state.putBooleanArray("selectedParts",chosenParts);
        state.putInt("screen",screen);
        if(infoPanel!=null&&infoPanel.dialog.isShowing())state.putInt("infoTab",infoPanel.index);
        state.putString("report",pendingReport);
    }
    @Override protected void onNewIntent(Intent i) {super.onNewIntent(i);setIntent(i);receive(i);}
    private void receive(Intent i) {
        tab(i.getBooleanExtra("showDownloads",false));
        if(Intent.ACTION_VIEW.equals(i.getAction()) && i.getData()!=null){
            jump(i.getDataString());return;
        }
        if(Intent.ACTION_PROCESS_TEXT.equals(i.getAction())){
            CharSequence value=i.getCharSequenceExtra(Intent.EXTRA_PROCESS_TEXT);
            if(value!=null)jump(value.toString());
            return;
        }
        if(Intent.ACTION_SEND.equals(i.getAction())) {
            CharSequence s=i.getCharSequenceExtra(Intent.EXTRA_TEXT);
            if(s!=null) {input.setText(s);parse();}
        }
    }
    private void paste() {
        ClipData clip=getSystemService(android.content.ClipboardManager.class).getPrimaryClip();
        if(clip==null || clip.getItemCount()==0 || clip.getItemAt(0).getText()==null) {
            toast("剪贴板里没有文字");return;
        }
        input.setText(clip.getItemAt(0).getText());
        input.setSelection(input.length());
    }
    private void hideKeyboard() {
        input.clearFocus();
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(input.getWindowToken(),0);
    }
    private void tab(boolean down){ page(down?2:0); }
    private void page(int index) {
        screen=index;boolean down=index==2;
        headerTitle.setText(new String[]{"B站视频解析","工具箱","下载管理","我的"}[index]);
        downloads=down;
        hideKeyboard();
        nav.removeAllViews();
        for(int i=0;i<4;i++) {
            final int target=i;boolean selected=index==i;
            int tint=selected?(WHITE==Color.WHITE?BLUE:0xffa7c6ff):MUTED;
            LinearLayout group=box(false);
            group.setGravity(Gravity.CENTER);
            ImageView icon=new ImageView(this);
            icon.setImageDrawable(glyph(new int[]{R.drawable.ic_parse,R.drawable.ic_grid,R.drawable.ic_download,R.drawable.ic_person}[i],tint,23));
            icon.setPadding(0,dp(4),0,dp(4));
            if(selected) icon.setBackground(shape(LIGHT,18));
            put(group,icon,44,30,0,0);
            put(group,text(new String[]{"解析","工具","下载","我的"}[i],12,tint,selected),WRAP,WRAP,3,0);
            group.setOnClickListener(v->page(target));
            group.setSelected(selected);
            if(rail)put(nav,group,FULL,0,0,1);else put(nav,group,0,FULL,0,1);
        }
        for(View v:new View[]{inputPanel,result,recent,quick}) v.setVisibility(index!=0?View.GONE:View.VISIBLE);
        tasks.setVisibility(down?View.VISIBLE:View.GONE);
        extras.removeAllViews();extras.setVisibility(index==1||index==3?View.VISIBLE:View.GONE);
        if(index==1) tools();if(index==3) account();
        if(down) showTasks();
        scroll.scrollTo(0,0);
    }
    private void reset() {
        generation++;request++;data=null;stream=null;currentLink=null;restoreSelection=null;chosenParts=null;
        partScroll=null;partCount=null;partStrip=null;
        result.removeAllViews();
        status.setVisibility(View.GONE);
        setBusy(false);
    }
    private void setBusy(boolean b) {
        buttonLabel(parseButton,b?"正在解析…":"开始解析");
        parseButton.setEnabled(!b);parseButton.setAlpha(b?.66f:1f);
        loading.setVisibility(b?View.VISIBLE:View.GONE);
    }
    private void error(String message) {
        status.setText(message);status.setVisibility(View.VISIBLE);
    }
    private void parse() {
        hideKeyboard();reset();
        String value=input.getText().toString().trim();
        if(!value.contains("\n")){
            try{value=VideoLink.normalize(value);}catch(Exception e){error(BiliApi.friendly(e));return;}
        }
        if(route(value)){nextTool=null;return;}
        final String launchTool=nextTool;nextTool=null;
        final VideoLink start;
        try {start=VideoLink.parse(value);}
        catch(Exception ex) {error(BiliApi.friendly(ex));return;}
        final int token=generation;
        setBusy(true);
        network.execute(()->{
            try {
                VideoLink link=BiliApi.resolve(start);
                JSONObject response=BiliApi.view(link);
                handler.post(()->{
                    if(token!=generation)return;
                    setBusy(false); data=response;part=response.optInt("selected",link.page-1);
                    showResult(token);
                    if(launchTool!=null&&data!=null)extra(launchTool);
                });
            } catch(Exception e) {
                handler.post(()->{if(token==generation){setBusy(false);Diagnostics.add(this,"解析 · "+BiliApi.friendly(e));error(BiliApi.friendly(e));}});
            }
        });
    }
    private JSONArray pages() { return data.optJSONArray("pages"); }
    private String title() {return data.optString("title");}
    private String partTitle(int index) {
        JSONObject page=pages().optJSONObject(index);
        return "P"+(index+1)+"  "+page.optString("part");
    }
    private String duration(long s) {
        return s>=3600?String.format(Locale.ROOT,"%d:%02d:%02d",s/3600,s/60%60,s%60):String.format(Locale.ROOT,"%02d:%02d",s/60,s%60);
    }
    private boolean[] chosenParts,restoreSelection;
    private String singleQuality;
    private void updateSelection(){
        buttonLabel(downloadButton,downloadLabel());
        qualityButton.setText(countParts(chosenParts)>1?
                "优先画质    "+BiliApi.quality(qn())+"    ·    逐集获取":singleQuality);
    }

    private static int countParts(boolean[] selected){
        int n=0;
        for(boolean on:selected)if(on)n++;
        return n;
    }
    private String downloadLabel(){
        int count=countParts(chosenParts);
        return count==0?"请选择分集":count>1?"下载所选 "+count+" 集":"下载视频";
    }
    private void applyParts(boolean[] selection,boolean reveal){
        int old=part;
        int quality=qn();
        chosenParts=selection.clone();
        for(int i=0;i<selection.length;i++)if(selection[i]){part=i;break;}
        refreshStrip(reveal);
        if(part!=old){
            remember();prepare(quality);
        }else if(stream!=null)updateSelection();
        else if(countParts(selection)==0)buttonLabel(downloadButton,downloadLabel());
    }
    private void selectPart(){pickParts(b->applyParts(b,true));}
    private void pickParts(java.util.function.Consumer<boolean[]> cb){
        final int token=generation;
        String[] labels=new String[pages().length()];
        long[] lengths=new long[labels.length];
        for(int i=0;i<labels.length;i++){labels[i]=partTitle(i);lengths[i]=partSeconds(i);}
        selectVideos("选择分集",labels,partImages(),chosenParts.clone(),b->{if(generation==token)cb.accept(b);},null,lengths);
    }
    private TextView option(String str,View.OnClickListener click) {
        TextView t=action(str,0,INK,FIELD,click);
        t.setGravity(Gravity.CENTER_VERTICAL);
        t.setSingleLine(); t.setEllipsize(TextUtils.TruncateAt.END);
        t.setCompoundDrawables(null,null,glyph(R.drawable.ic_right,MUTED,17),null);
        t.setTextSize(14);return t;
    }
    private String uploader(){
        JSONObject owner=data.optJSONObject("owner");
        if(owner==null||owner.isNull("name"))return "";
        return owner.optString("name").trim();
    }
    private void remember() {
        String bv=data.optString("bvid");
        currentLink=data.has("kind")?(bv.startsWith("course")?"courseep":"ep")+pages().optJSONObject(part).optLong("ep"):bv+"?p="+(part+1);
        try {
            History.record(this,"recent",new JSONObject().put("title",title()).put("author",uploader()).put("link",currentLink).put("pic",data.optString("pic").split("[?]",2)[0])
                .put("desc",bv+(pages().length()>1?"   ·   P"+(part+1):"")));
            history();
        } catch(JSONException ignored){}
    }
    private void showResult(int token) {
        if(pages()==null || pages().optJSONObject(part)==null){error("未找到可下载的分 P");return;}
        chosenParts=new boolean[pages().length()];
        chosenParts[part]=true;
        if(restoreSelection!=null&&restoreSelection.length==chosenParts.length&&(restoreSelection[part]||countParts(restoreSelection)==0))
            chosenParts=restoreSelection;
        restoreSelection=null;
        remember();
        LinearLayout panel=card();row(result,panel,16);
        String picture=data.optString("pic");
        poster=new ImageView(this);
        if(!picture.isEmpty()){
            poster.setAdjustViewBounds(true);poster.setMaxHeight(dp(245));poster.setMinimumHeight(dp(90));
            poster.setContentDescription("查看完整封面");poster.setBackground(shape(FIELD,4));
            poster.setOnClickListener(v->extra("cover"));
            previews.bind(poster,picture,true);
            row(panel,poster,0);
        }
        LinearLayout info=box(false);
        TextView headline=text(title(),16,INK,true);headline.setMaxLines(2);
        headline.setEllipsize(TextUtils.TruncateAt.END);row(info,headline,0);
        JSONObject owner=data.optJSONObject("owner");
        long mid=owner==null?0:owner.optLong("mid");
        if(!uploader().isEmpty()||mid>0){
            LinearLayout line=box(true);
            line.setPadding(dp(9),dp(8),dp(9),dp(8));
            line.setBackground(mid>0?tap(FIELD,4):shape(FIELD,4));
            ImageView face=new ImageView(this);
            face.setContentDescription("UP 主头像");
            face.setBackground(shape(LIGHT,4));face.setClipToOutline(true);
            face.setImageDrawable(glyph(R.drawable.ic_person,MUTED,24));
            if(!owner.isNull("face")&&!owner.optString("face").isEmpty())previews.bind(face,owner.optString("face"),false);
            put(line,face,38,38,0,0);gap(line,10);
            LinearLayout bio=box(false);
            String name=uploader();
            TextView by=text(name.isEmpty()?"UP 主":"UP 主  "+name,14,INK,true);
            by.setMaxLines(2);by.setEllipsize(TextUtils.TruncateAt.END);row(bio,by,0);
            put(line,bio,0,WRAP,0,1);
            if(mid>0){
                row(bio,text("UID "+mid,12,MUTED,false),2);
                TextView space=text("看投稿",13,WHITE==Color.WHITE?BLUE:0xffa7c6ff,true);
                space.setCompoundDrawables(null,null,glyph(R.drawable.ic_right,space.getCurrentTextColor(),16),null);
                gap(line,6);put(line,space,WRAP,WRAP,0,0);
                line.setOnClickListener(v->browse(String.valueOf(mid),false,1));
            }
            row(info,line,10);
        }
        List<String> summary=new ArrayList<>();
        if(pages().length()==1&&data.optLong("duration")>0)summary.add("时长 "+duration(data.optLong("duration")));
        long pub=data.optLong("pubdate");
        if(pub>0)summary.add(new SimpleDateFormat("yyyy-MM-dd",Locale.ROOT).format(new Date(pub*1000))+" 发布");
        if(!summary.isEmpty())row(info,text(String.join("   ·   ",summary),13,MUTED,false),6);
        row(panel,info,picture.isEmpty()?0:12);
        if(pages().length()>1)inlineEpisodes(panel);
        qualityButton=option("",v->selectQuality());
        put(panel,qualityButton,FULL,46,10,0);
        downloadButton=primary("下载视频",R.drawable.ic_download,v->{
            if(countParts(chosenParts)==0){selectPart();return;}
            if(stream==null) prepare(prefs.getInt("qn",64));else startDownload();
        });
        put(panel,downloadButton,FULL,48,14,0);
        if(data.optJSONObject("ugc_season")!=null)put(panel,option("查看合集并批量下载",v->collection()),FULL,44,10,0);
        LinearLayout more=box(true);
        put(more,action("综合下载",0,BLUE,LIGHT,v->multi()),0,43,0,1);gap(more,7);
        put(more,action("字幕与弹幕",0,BLUE,LIGHT,v->captionPicker()),0,43,0,1);
        row(panel,more,9);
        put(panel,action("在哔哩哔哩客户端打开",0,BLUE,FIELD,v->openOfficial(canonical())),FULL,40,9,0);
        result.post(()->{
            if(screen==0&&token==generation&&panel.isAttachedToWindow())scroll.smoothScrollTo(0,result.getTop());
        });
        prepare(prefs.getInt("qn",64));
    }
    private void selectQuality() {
        if(stream==null) return;
        JSONArray q=stream.optJSONArray("accept_quality");
        if(q==null) return;
        String[] labels=new String[q.length()];int selected=-1;
        for(int i=0;i<labels.length;i++) {
            labels[i]=BiliApi.quality(q.optInt(i));
            if(q.optInt(i)==stream.optInt("quality")) selected=i;
        }
        new AlertDialog.Builder(this).setTitle("选择画质").setSingleChoiceItems(labels,selected,(dialog,i)->{
            dialog.dismiss();prepare(q.optInt(i));
        }).show();
    }
    private void prepare(int qn) {
        final int id=++request;
        final JSONObject job=job(part,qn,"video");
        status.setVisibility(View.GONE);
        stream=null;qualityButton.setText("正在获取画质…");qualityButton.setEnabled(false);
        downloadButton.setEnabled(false);downloadButton.setAlpha(.5f);buttonLabel(downloadButton,downloadLabel());
        network.execute(()->{
            try {
                JSONObject d=available(job);
                int actual=d.getInt("quality");
                long size=d.has("durl")?d.getJSONArray("durl").getJSONObject(0).optLong("size"):0;
                handler.post(()->{
                    if(id!=request)return;
                    stream=d;
                    String label="画质    "+BiliApi.quality(actual)+(d.has("durl")?"    ·    MP4":"    ·    DASH 合并");
                    if(size>0) label+=String.format(Locale.ROOT,"    ·    %.1f MB",size/1048576d);
                    qualityButton.setSingleLine();singleQuality=label;updateSelection();
                    qualityButton.setEnabled(d.optJSONArray("accept_quality")!=null);
                    downloadButton.setEnabled(true);downloadButton.setAlpha(1);
                    if(actual<qn) toast("当前可用画质为 "+BiliApi.quality(actual));
                });
            } catch(Exception e) {
                handler.post(()->{
                    if(id!=request)return;
                    qualityButton.setText(BiliApi.friendly(e));
                    qualityButton.setSingleLine(false);qualityButton.setMaxLines(2);
                    buttonLabel(downloadButton,"重试");downloadButton.setEnabled(true);downloadButton.setAlpha(1);
                });
            }
        });
    }
    private void startDownload() {
        if(countParts(chosenParts)>1){
            JSONArray jobs=new JSONArray();
            for(int i=0;i<chosenParts.length;i++)if(chosenParts[i])jobs.put(job(i,qn(),"video"));
            enqueue(jobs);return;
        }
        JSONObject item=job(part,stream.optInt("quality",64),stream.has("durl")?"video":"merge");
        if(stream.has("durl"))val(item,"file",stream.optJSONArray("durl").optJSONObject(0));
        enqueue(new JSONArray().put(item));
    }
    private void enqueue(JSONArray jobs) {
        if(jobs.length()==0){toast("没有选中可下载的项目");return;}
        if(DownloadService.active==null&&DownloadService.restorable(this).length()>0){
            new AlertDialog.Builder(this).setTitle("保留上次未完成的任务？")
                .setPositiveButton("一起恢复",(d,w)->{
                    JSONArray q=DownloadService.restorable(this);
                    for(int k=0;k<jobs.length();k++)q.put(jobs.opt(k));dispatch(q);
                }).setNegativeButton("只添加新任务",(d,w)->dispatch(jobs)).show();return;
        }
        dispatch(jobs);
    }
    private void dispatch(JSONArray jobs){
        int start=0;
        try {
            while(start<jobs.length()){
                JSONArray group=new JSONArray();
                for(int j=0;j<30 && start<jobs.length();j++)group.put(jobs.opt(start++));
                Intent i=new Intent(this,DownloadService.class).putExtra("jobs",group.toString());
                startForegroundService(i);
            }
        } catch(RuntimeException e){toast("暂时无法启动下载，请稍后重试");return;}
        tab(true);
        if(Build.VERSION.SDK_INT>=33 && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=0
                && !getPreferences(0).getBoolean("notified",false)) {
            getPreferences(0).edit().putBoolean("notified",true).apply();
            requestPermissions(new String[]{android.Manifest.permission.POST_NOTIFICATIONS},1);
        }
    }
    private void section(LinearLayout parent,String title,String key,boolean clear) {
        LinearLayout line=box(true);
        TextView h=text(title,18,INK,true);
        if(key.equals("recent")) {
            h.setCompoundDrawables(glyph(R.drawable.ic_clock,INK,20),null,null,null);
            h.setCompoundDrawablePadding(dp(7));
        }
        put(line,h,0,40,0,1);
        if(clear&&key.equals("recent")){
            TextView select=action("多选下载",0,BLUE,LIGHT,v->pickRecent());
            select.setTextSize(14);put(line,select,WRAP,40,0,0);
        }
        if(clear) {
            TextView button=action("清空",0,MUTED,0,v->new AlertDialog.Builder(this)
                .setTitle("清空"+title+"？").setMessage("只清除本机记录，已下载的文件会保留。")
                .setNegativeButton("取消",null).setPositiveButton("清空",(dialog,which)->{
                    History.clear(this,key);history();if(downloads)showTasks();
                }).show());
            button.setTextSize(14);put(line,button,WRAP,40,0,0);
        }
        row(parent,line,0);
    }
    private void empty(LinearLayout parent,String label,String hint) {
        ImageView art=new ImageView(this);art.setImageResource(R.drawable.empty);
        put(parent,art,170,118,30,0);
        put(parent,text(label,16,INK,true),WRAP,WRAP,4,0);
        TextView note=text(hint,14,MUTED,false);note.setGravity(Gravity.CENTER);
        put(parent,note,WRAP,WRAP,8,0);
    }
    private void item(LinearLayout parent,String name,String note,boolean play,String pic,View.OnClickListener action) {
        LinearLayout l=box(true); l.setBackground(tap(WHITE,16));l.setPadding(dp(13),dp(14),dp(12),dp(14));
        ImageView symbol=new ImageView(this);symbol.setImageDrawable(glyph(play?R.drawable.ic_play:R.drawable.ic_parse,BLUE,20));
        symbol.setBackground(shape(LIGHT,12)); symbol.setPadding(dp(9),dp(9),dp(9),dp(9));
        if(pic!=null&&!pic.isEmpty()){
            symbol.setPadding(0,0,0,0);previews.bind(symbol,pic,false);
            put(l,symbol,76,48,0,0);
        }else put(l,symbol,40,40,0,0);
        gap(l,12);
        LinearLayout labels=box(false);
        TextView h=text(name,15,INK,true);h.setMaxLines(2);h.setEllipsize(TextUtils.TruncateAt.END);
        row(labels,h,0);row(labels,text(note,12,MUTED,false),5);
        put(l,labels,0,WRAP,0,1);
        ImageView right=new ImageView(this);right.setImageDrawable(glyph(R.drawable.ic_right,MUTED,18));
        put(l,right,18,18,0,0);
        l.setOnClickListener(action);row(parent,l,9);
    }
    private void pickRecent(){
        JSONArray records=History.read(this,"recent");
        List<String> titles=new ArrayList<>(),pics=new ArrayList<>(),links=new ArrayList<>();
        for(int i=0;i<records.length();i++){
            JSONObject r=records.optJSONObject(i);
            if(r==null||r.optString("link").isEmpty())continue;
            titles.add(r.optString("title")+"\n"+r.optString("desc"));
            pics.add(r.optString("pic"));links.add(r.optString("link"));
        }
        selectVideos("最近解析 · 可多选",titles.toArray(new String[0]),pics,new boolean[links.size()],b->{
            List<String> selected=new ArrayList<>();
            for(int i=0;i<b.length;i++)if(b[i])selected.add(links.get(i));
            sendLinks(selected);
        });
    }
    private void history() {
        recent.removeAllViews();
        JSONArray records=History.read(this,"recent");
        section(recent,"最近解析","recent",records.length()>0);
        if(records.length()==0) empty(recent,"还没有解析记录","从 B 站分享视频到这里，也能直接解析");
        for(int j=0;j<records.length();j++) {
            JSONObject r=records.optJSONObject(j);
            if(r!=null) item(recent,r.optString("title"),(r.optString("author").isEmpty()?"":r.optString("author")+"  ·  ")+r.optString("desc"),false,j<8?r.optString("pic"):"",v->{
                input.setText(r.optString("link"));scroll.scrollTo(0,0);parse();
            });
        }
    }
    private void showTasks() {
        tasks.removeAllViews();
        displayed=DownloadService.active;
        revision=displayed==null?0:displayed.revision;
        locationCard(tasks,0);
        if(displayed==null && DownloadService.restorable(this).length()>0)
            put(tasks,action("恢复上次未完成的任务",0,BLUE,LIGHT,v->restore()),FULL,46,12,0);
        if(displayed!=null) {
            LinearLayout c=card();row(tasks,c,14);
            row(c,text(modeLabel(displayed.mode)+"  ·  "+displayed.title,16,INK,true),0);
            progress=new ProgressBar(this,null,android.R.attr.progressBarStyleHorizontal);
            put(c,progress,FULL,8,16,0);
            taskStatus=text(displayed.detail,14,BLUE,false);row(c,taskStatus,10);
            TextView stop=action("取消下载",0,MUTED,FIELD,v->{if(displayed!=null)displayed.cancel();});
            LinearLayout controls=box(true);
            boolean recording=displayed.mode.equals("record");
            TextView pause=action(recording?"停止并保存":displayed.paused?"继续":"暂停",0,BLUE,LIGHT,v->{
                if(displayed==null)return;
                if(recording)displayed.stopRecording();
                else displayed.paused=!displayed.paused;
                showTasks();
            });
            if(displayed.ffSession==0){put(controls,pause,0,44,0,1);gap(controls,8);}
            put(controls,stop,0,44,0,1);row(c,controls,12);
            if(!displayed.pending.isEmpty()) {
                put(c,action("管理等待队列  ·  "+displayed.pending.size(),0,BLUE,FIELD,v->queueDialog()),FULL,44,9,0);
            }
        } else if(!DownloadService.lastError.isEmpty()) {
            row(tasks,text(DownloadService.lastError,15,0xffb33250,false),16);
        }
        if(!DownloadService.failed.isEmpty())put(tasks,action("查看失败任务  ·  "+DownloadService.failed.size(),0,BLUE,LIGHT,v->{
            ArrayList<JSONObject> failed=new ArrayList<>(DownloadService.failed);
            String[] names=new String[failed.size()];
            for(int i=0;i<names.length;i++)names[i]=failed.get(i).optString("title")+"\n"+failed.get(i).optString("reason","任务失败");
            selectMany("选择要重试的任务",names,new boolean[names.length],b->{
                JSONArray q=new JSONArray();
                for(int i=0;i<b.length;i++)if(b[i]&&DownloadService.failed.remove(failed.get(i)))q.put(failed.get(i));
                enqueue(q);
            });
        }),FULL,44,12,0);
        JSONArray records=History.read(this,"downloads");
        LinearLayout done=box(false);row(tasks,done,16);
        section(done,"下载记录","downloads",records.length()>0);
        if(records.length()==0 && displayed==null) empty(done,"还没有下载记录","解析后选择分 P 和画质，即可下载视频");
        records(done,records);
    }
    private final Runnable tick=new Runnable() {
        public void run() {
            if(!resumed)return;
            if(downloads) {
                if(displayed!=DownloadService.active || (displayed!=null && revision!=displayed.revision)) showTasks();
                if(displayed!=null) {
                    progress.setIndeterminate(displayed.percent<0);
                    progress.setProgress(displayed.percent);
                    taskStatus.setText(displayed.paused?"已暂停":displayed.detail);
                }
            }
            handler.postDelayed(this,400);
        }
    };
    @Override protected void onResume(){super.onResume();resumed=true;if(downloads)showTasks();if(screen==3&&infoPanel==null){
            int y=scroll.getScrollY();page(3);scroll.post(()->{if(screen==3)scroll.scrollTo(0,y);});
        }
        tick.run();}
    @Override protected void onPause(){resumed=false;handler.removeCallbacks(tick);super.onPause();}
    @Override protected void onDestroy(){rikka.shizuku.Shizuku.removeRequestPermissionResultListener(permissionResult);if(infoPanel!=null)infoPanel.dialog.dismiss();generation++;request++;previews.close();network.shutdownNow();handler.removeCallbacksAndMessages(null);super.onDestroy();}

    private SharedPreferences prefs;
    private boolean rail;
    private int pageBackground=0xfff5f7fc;
    private String[] palettes(){
        return prefs.contains("pack") ? new String[]{"晴空蓝","夜色","樱花粉","松石绿",prefs.getString("pack","导入主题")} :
                new String[]{"晴空蓝","夜色","樱花粉","松石绿"};
    }
    private int screen,revision;
    private LinearLayout quick,extras;
    private JSONObject local;
    private static JSONObject val(JSONObject j,String k,Object v){
        try{return j.put(k,v);}catch(JSONException e){throw new IllegalArgumentException(k);}
    }
    private static JSONObject item(String mode,String name){
        return val(val(new JSONObject(),"mode",mode),"title",name);
    }
    private JSONObject job(int p,int qn,String m){
        try{return Catalog.job(data,p,qn,m);}catch(JSONException e){throw new IllegalArgumentException("分集信息不完整");}
    }
    private int qn(){return stream==null?prefs.getInt("qn",64):stream.optInt("quality",64);}
    private JSONObject available(JSONObject job)throws Exception{
        JSONObject direct=null;
        try{direct=BiliApi.direct(job);}catch(Exception ignored){}
        if(direct!=null&&direct.optInt("quality")>=job.optInt("qn"))return direct;
        try{
            JSONArray all=Catalog.dash(job).getJSONArray("video");
            int best=Catalog.best(all,job.getInt("qn"),"avc",false).getInt("id");
            if(direct!=null&&best<=direct.optInt("quality"))return direct;
            TreeSet<Integer> ids=new TreeSet<>(Collections.reverseOrder());
            for(int i=0;i<all.length();i++)ids.add(all.getJSONObject(i).getInt("id"));
            return new JSONObject().put("quality",best).put("accept_quality",new JSONArray(ids));
        }catch(Exception e){if(direct!=null)return direct;throw e;}
    }
    private void grid(LinearLayout host,String[] names,int[] icons,Runnable[] clicks){
        LinearLayout line=box(true);
        for(int i=0;i<names.length;i++){
            if(i%4==0){line=box(true);row(host,line,12);}
            LinearLayout cell=box(false);cell.setBackground(tap(0,4));cell.setGravity(Gravity.CENTER);
            ImageView icon=new ImageView(this);
            icon.setImageDrawable(glyph(icons[i],BLUE,23));icon.setBackground(shape(LIGHT,5));
            icon.setPadding(dp(7),dp(7),dp(7),dp(7));put(cell,icon,38,38,0,0);
            TextView t=text(names[i],13,INK,false);t.setGravity(Gravity.CENTER);t.setMaxLines(2);
            put(cell,t,FULL,WRAP,6,0);
            final Runnable run=clicks[i];
            cell.setOnClickListener(v->run.run());put(line,cell,0,76,0,1);
        }
    }
    private interface Pick {void take(int i);}
    private interface Value {void take(String text);}
    private interface Result<T>{void take(T data)throws Exception;}
    private void choose(String label,String[] opts,Pick pick){
        new AlertDialog.Builder(this).setTitle(label).setItems(opts,(d,i)->pick.take(i))
                .setNegativeButton("取消",null).show();
    }
    private void prompt(String label,String hint,boolean multi,Value done){
        EditText t=new EditText(this);
        t.setHint(hint);t.setTextSize(15);t.setMinLines(multi?5:1);t.setMaxLines(multi?10:2);
        t.setGravity(Gravity.TOP);t.setPadding(dp(18),dp(15),dp(18),dp(15));
        if(multi)t.setText(input.getText());
        new AlertDialog.Builder(this).setTitle(label).setView(t).setNegativeButton("取消",null)
            .setPositiveButton("继续",(d,i)->{
                String value=t.getText().toString().trim();
                if(value.isEmpty())toast("请输入内容");else done.take(value);
            }).show();
    }
    private <T> void fetch(String label,Callable<T> block,Result<T> success){
        AlertDialog dlg=new AlertDialog.Builder(this).setTitle(label).setMessage("正在获取，请稍候…").setNegativeButton("取消",null).show();
        network.execute(()->{
            try{
                T t=block.call();
                handler.post(()->{
                    if(!dlg.isShowing()||isFinishing()||isDestroyed())return;
                    dlg.dismiss();
                    try{success.take(t);}catch(Exception e){toast("返回内容不完整");}
                });
            }catch(Exception e){
                handler.post(()->{
                    if(!dlg.isShowing()||isFinishing()||isDestroyed())return;
                    String message=BiliApi.friendly(e);
                    dlg.setMessage(message);dlg.getButton(-2).setText("关闭");
                    Diagnostics.add(this,label+" · "+message);
                });
            }
        });
    }
    private void queueDialog(){
        DownloadService service=displayed;
        if(service==null)return;
        List<JSONObject> items=new ArrayList<>(service.pending);
        String[] titles=new String[items.size()];
        for(int i=0;i<items.size();i++)titles[i]=items.get(i).optString("title")+" · "+modeLabel(items.get(i).optString("mode"));
        boolean[] selected=new boolean[items.size()];
        new AlertDialog.Builder(this).setTitle("等待下载").setMultiChoiceItems(titles,selected,null)
            .setPositiveButton("移出所选",(d,w)->{
                for(int i=0;i<selected.length;i++)if(selected[i])service.pending.remove(items.get(i));service.snapshot();showTasks();
            }).setNegativeButton("返回",null).show();
    }
    private String modeLabel(String m){
        for(int i=0;i<DownloadService.KEYS.length;i++)if(DownloadService.KEYS[i].equals(m))return DownloadService.TYPES[i];
        switch(m){
            case "record":return "直播录制";case "local":return "视频工具";case "emoji":return "表情包";
            case "merge":return "音视频合并";case "song":return "歌曲";case "replay":return "直播回放";
            default:return "视频";
        }
    }
    private void selectMany(String label,String[] names,boolean[] checked,java.util.function.Consumer<boolean[]> cb){
        if(names.length==0){toast("暂无可选内容");return;}
        AlertDialog d=new AlertDialog.Builder(this).setTitle(label).setMultiChoiceItems(names,checked,null)
            .setNegativeButton("返回",null).setNeutralButton("全选",null).setPositiveButton("确定",null).show();
        d.getButton(-3).setOnClickListener(v->{
            boolean all=true;for(boolean b:checked)all&=b;
            for(int i=0;i<checked.length;i++){d.getListView().setItemChecked(i,!all);checked[i]=!all;}
            d.getButton(-3).setText(all?"全选":"取消全选");
        });
        d.getButton(-1).setOnClickListener(v->{
            for(boolean b:checked)if(b){d.dismiss();cb.accept(checked);return;}
            toast("请至少选择一项");
        });
    }
    private void formats(java.util.function.Consumer<boolean[]> cb){
        boolean[] types=new boolean[DownloadService.KEYS.length];types[0]=true;
        selectMany("下载内容",DownloadService.TYPES,types,cb);
    }
    private List<String> partImages(){
        List<String> result=new ArrayList<>();
        for(int i=0;i<pages().length();i++)result.add(picture(pages().optJSONObject(i)));
        return result;
    }
    // Both the inline strip and the full grid use this view. No selection state lives in the adapter.
    private final class VideoCard extends LinearLayout implements Checkable {
        private final ImageView art;
        private final TextView number,title,mark,time;
        private final FrameLayout cover;
        private boolean checked;
        private String source;
        VideoCard(boolean compact){
            super(MainActivity.this);
            setOrientation(VERTICAL);setPadding(dp(4),dp(4),dp(4),dp(4));
            cover=new FrameLayout(MainActivity.this);
            cover.setClipToOutline(true);
            put(this,cover,FULL,compact?70:92,0,0);
            art=new ImageView(MainActivity.this);
            cover.addView(art,new FrameLayout.LayoutParams(FULL,FULL));
            number=text("",compact?21:26,accent(),true);
            number.setGravity(Gravity.CENTER);
            cover.addView(number,new FrameLayout.LayoutParams(FULL,FULL));
            time=text("",11,Color.WHITE,true);
            time.setBackground(shape(0xb0172132,3));time.setPadding(dp(4),dp(1),dp(4),dp(1));
            FrameLayout.LayoutParams stamp=new FrameLayout.LayoutParams(WRAP,WRAP,Gravity.BOTTOM|Gravity.END);
            stamp.bottomMargin=stamp.rightMargin=dp(5);cover.addView(time,stamp);
            mark=text("",14,Color.WHITE,true);mark.setGravity(Gravity.CENTER);
            FrameLayout.LayoutParams corner=new FrameLayout.LayoutParams(dp(20),dp(20),Gravity.TOP|Gravity.START);
            corner.topMargin=corner.leftMargin=dp(5);cover.addView(mark,corner);
            title=text("",13,INK,true);title.setEllipsize(TextUtils.TruncateAt.END);
            title.setLines(compact?1:2);title.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);
            title.setPadding(dp(4),0,dp(4),dp(4));row(this,title,6);
        }
        void bind(int index,String label,String image,long duration,boolean selected){
            title.setText(label);
            String url=image==null?"":image;
            boolean hasImage=!url.isEmpty();
            if(!url.equals(source)){
                source=url;
                if(hasImage)previews.bind(art,url,false);
                else{art.setTag(null);art.setImageDrawable(null);}
            }
            art.setVisibility(hasImage?VISIBLE:GONE);
            number.setVisibility(hasImage?GONE:VISIBLE);
            number.setText(String.format(Locale.ROOT,"%02d",index+1));
            GradientDrawable surface=new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                    hasImage?new int[]{FIELD,FIELD}:new int[]{LIGHT,FIELD});
            surface.setCornerRadius(dp(3));cover.setBackground(surface);
            time.setVisibility(duration>0?VISIBLE:GONE);
            time.setText(duration>0?duration(duration):"");
            setContentDescription(label+(duration>0?"，时长 "+duration(duration):""));
            setChecked(selected);
        }
        @Override public void setChecked(boolean value){
            checked=value;
            mark.setText(value?"✓":"");
            GradientDrawable check=shape(value?BLUE:0xe6ffffff,4);
            check.setStroke(dp(1),value?Color.WHITE:0xff9aaac0);
            mark.setBackground(check);
            GradientDrawable frame=shape(value?LIGHT:WHITE,5);
            frame.setStroke(dp(value?2:1),value?BLUE:(WHITE==Color.WHITE?0xffdce4ef:0xff394a60));
            setBackground(frame);
            title.setTextColor(value?accent():INK);
            if(Build.VERSION.SDK_INT>=30)setStateDescription(value?"已选":"未选");
        }
        @Override public boolean isChecked(){return checked;}
        @Override public void toggle(){setChecked(!checked);}
        @Override public void onInitializeAccessibilityNodeInfo(android.view.accessibility.AccessibilityNodeInfo info){
            super.onInitializeAccessibilityNodeInfo(info);
            info.setCheckable(true);info.setChecked(checked);
        }
    }
    private long partSeconds(int index){
        JSONObject p=pages().optJSONObject(index);
        return p==null?0:p.optLong("duration");
    }
    private GridView videoGrid(int widthDp){
        GridView grid=new GridView(this);
        grid.setNumColumns(Math.max(2,Math.min(5,widthDp/160)));
        grid.setStretchMode(GridView.STRETCH_COLUMN_WIDTH);
        grid.setHorizontalSpacing(dp(10));grid.setVerticalSpacing(dp(10));
        grid.setChoiceMode(AbsListView.CHOICE_MODE_MULTIPLE);
        grid.setSelector(new ColorDrawable(Color.TRANSPARENT));
        grid.setVerticalScrollBarEnabled(false);
        return grid;
    }
    private BaseAdapter cardAdapter(List<String> labels,List<String> images,List<Integer> filter,long[] durations){
        return new BaseAdapter(){
            public int getCount(){return filter==null?labels.size():filter.size();}
            public long getItemId(int pos){return filter==null?pos:filter.get(pos);}
            public String getItem(int pos){return labels.get((int)getItemId(pos));}
            public View getView(int pos,View recycled,ViewGroup parent){
                VideoCard card=recycled instanceof VideoCard?(VideoCard)recycled:new VideoCard(false);
                int index=(int)getItemId(pos);
                card.bind(index,labels.get(index),images.get(index),durations==null?0:durations[index],
                          ((GridView)parent).isItemChecked(pos));
                return card;
            }
        };
    }
    private TextView partCount;
    private LinearLayout partStrip;
    private HorizontalScrollView partScroll;
    private int firstCard;
    private void inlineEpisodes(LinearLayout panel){
        LinearLayout header=box(true);
        put(header,text("选集",16,INK,true),WRAP,WRAP,0,0);gap(header,9);
        partCount=text("",13,MUTED,false);put(header,partCount,0,WRAP,0,1);
        TextView all=action("全部 "+chosenParts.length+" 集",0,accent(),0,v->selectPart());
        all.setCompoundDrawables(null,null,glyph(R.drawable.ic_right,accent(),16),null);
        all.setPadding(dp(6),0,0,0);all.setTextSize(14);put(header,all,WRAP,44,0,0);
        row(panel,header,6);
        partScroll=new HorizontalScrollView(this);partScroll.setHorizontalScrollBarEnabled(false);
        partStrip=box(true);partScroll.addView(partStrip);
        row(panel,partScroll,0);
        firstCard=-1;
        refreshStrip(true);
    }
    private void refreshStrip(boolean reveal){
        int n=chosenParts.length;
        partCount.setText("已选 "+countParts(chosenParts)+" 集");
        // Limit eager thumbnail requests. The complete picker recycles cells for large series.
        if(firstCard<0||part<firstCard||part>=firstCard+10){
            firstCard=Math.max(0,Math.min(part-1,n-10));
            partStrip.removeAllViews();
            for(int i=firstCard;i<Math.min(n,firstCard+10);i++){
                final int index=i;
                VideoCard card=new VideoCard(true);
                String url=picture(pages().optJSONObject(i));
                card.bind(i,partTitle(i),url,partSeconds(i),chosenParts[i]);
                card.setOnClickListener(v->{
                    boolean[] selection=chosenParts.clone();selection[index]=!selection[index];
                    applyParts(selection,false);
                });
                card.setOnLongClickListener(v->previewImage(partTitle(index),url));
                if(i>firstCard)gap(partStrip,9);
                put(partStrip,card,132,WRAP,0,0);
            }
            if(firstCard+10<n||firstCard>0){
                gap(partStrip,9);
                put(partStrip,action("全部选集",0,accent(),LIGHT,v->selectPart()),92,106,0,0);
            }
            reveal=true;
        }
        for(int i=firstCard;i<Math.min(n,firstCard+10);i++)
            ((VideoCard)partStrip.getChildAt((i-firstCard)*2)).setChecked(chosenParts[i]);
        if(reveal){
            HorizontalScrollView view=partScroll;
            int offset=dp((part-firstCard)*141);
            view.post(()->view.scrollTo(offset,0));
        }
    }
    private void selectVideos(String title,String[] labels,List<String> urls,boolean[] checks,java.util.function.Consumer<boolean[]> accept){
        selectVideos(title,labels,urls,checks,accept,null,null);
    }
    private void selectVideos(String title,String[] labels,List<String> urls,boolean[] checks,java.util.function.Consumer<boolean[]> accept,Runnable next,long[] durations){
        if(labels.length==0){toast("暂无可选视频");return;}
        int w=Math.min(840,getResources().getConfiguration().screenWidthDp);
        int h=getResources().getConfiguration().screenHeightDp;
        LinearLayout body=box(false);body.setBackground(shape(WHITE,5));
        body.setPadding(dp(16),dp(9),dp(16),dp(14));
        LinearLayout bar=box(true);
        put(bar,text(title,18,INK,true),0,WRAP,0,1);
        TextView close=action("取消",0,MUTED,0,null);
        close.setPadding(dp(8),0,0,0);put(bar,close,WRAP,44,0,0);row(body,bar,0);
        EditText search=new EditText(this);
        search.setHint("搜索标题或序号");search.setHintTextColor(MUTED);search.setTextColor(INK);
        search.setTextSize(14);search.setSingleLine();search.setBackground(shape(FIELD,5));
        search.setCompoundDrawables(glyph(R.drawable.ic_search,MUTED,18),null,null,null);
        search.setCompoundDrawablePadding(dp(8));search.setPadding(dp(12),0,dp(12),0);
        search.setImeOptions(EditorInfo.IME_ACTION_DONE);
        boolean searchable=labels.length>8;
        if(searchable){
            put(body,search,FULL,42,5,0);
            search.setOnEditorActionListener((v,action,event)->{
                if(action!=EditorInfo.IME_ACTION_DONE)return false;
                getSystemService(InputMethodManager.class).hideSoftInputFromWindow(v.getWindowToken(),0);
                body.requestFocus();return true;
            });
        }
        LinearLayout actions=box(true);
        TextView total=text("",13,MUTED,false);put(actions,total,0,WRAP,0,1);
        TextView invert=action("反选",0,accent(),0,null),all=action("全选",0,accent(),0,null);
        for(TextView b:new TextView[]{invert,all}){
            b.setTextSize(14);b.setPadding(dp(10),0,dp(4),0);
            put(actions,b,WRAP,44,0,0);
        }
        row(body,actions,0);
        GridView grid=videoGrid(w);
        List<Integer> visible=new ArrayList<>();
        BaseAdapter adapter=cardAdapter(Arrays.asList(labels),urls,visible,durations);
        grid.setAdapter(adapter);
        put(body,grid,FULL,0,0,1);
        TextView none=text("没有匹配的分集",14,MUTED,false);none.setGravity(Gravity.CENTER);
        put(body,none,FULL,0,0,1);grid.setEmptyView(none);
        LinearLayout footer=box(true);
        TextView more=action("下一页",0,accent(),LIGHT,null);
        if(next!=null){put(footer,more,0,48,0,1);gap(footer,10);}
        TextView ok=action("确定",0,Color.WHITE,BLUE,null);
        put(footer,ok,0,48,0,2);row(body,footer,12);
        int cols=Math.max(2,Math.min(5,w/160));
        int rows=(labels.length+cols-1)/cols;
        int desired=184+(searchable?47:0)+rows*165;
        int height=Math.min(h>520?h-42:h,desired);
        Dialog dialog=bottomPanel(body,dp(height),840);
        body.setFocusableInTouchMode(true);body.requestFocus();
        close.setOnClickListener(v->dialog.dismiss());
        int[] count={countParts(checks)};
        Runnable update=()->{
            boolean full=!visible.isEmpty();
            for(int index:visible)if(!checks[index]){full=false;break;}
            all.setText(full?"取消全选":visible.size()==checks.length?"全选":"全选结果");
            all.setEnabled(!visible.isEmpty());invert.setEnabled(!visible.isEmpty());
            total.setText(visible.size()==checks.length?"共 "+checks.length+(durations==null?" 项":" 集"):"匹配 "+visible.size()+" 项");
            ok.setEnabled(count[0]>0);ok.setAlpha(count[0]>0?1:.48f);
            ok.setText("确定 ("+count[0]+")");
            more.setEnabled(count[0]==0);more.setAlpha(count[0]==0?1:.48f);
        };
        Runnable reload=()->{
            String key=search.getText().toString().trim().toLowerCase(Locale.ROOT);
            grid.clearChoices();visible.clear();
            for(int i=0;i<labels.length;i++)
                if(key.isEmpty()||labels[i].toLowerCase(Locale.ROOT).contains(key)||Integer.toString(i+1).equals(key))
                    visible.add(i);
            adapter.notifyDataSetChanged();
            for(int i=0;i<visible.size();i++)if(checks[visible.get(i)])grid.setItemChecked(i,true);
            grid.setSelection(0);update.run();
        };
        reload.run();
        if(durations!=null&&part>=cols)grid.setSelection(part-part%cols);
        search.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int a,int b,int c){}
            public void onTextChanged(CharSequence s,int a,int b,int c){reload.run();}
            public void afterTextChanged(Editable e){}
        });
        grid.setOnItemClickListener((p,v,pos,id)->{
            int i=visible.get(pos);
            boolean on=grid.isItemChecked(pos);
            if(checks[i]!=on)count[0]+=on?1:-1;
            checks[i]=on;update.run();
        });
        grid.setOnItemLongClickListener((p,v,pos,id)->previewImage(labels[visible.get(pos)],urls.get(visible.get(pos))));
        View.OnClickListener change=v->{
            boolean on=grid.getCheckedItemCount()!=visible.size();
            for(int j=0;j<visible.size();j++){
                int i=visible.get(j);
                checks[i]=v==invert?!checks[i]:on;
                grid.setItemChecked(j,checks[i]);
            }
            count[0]=countParts(checks);update.run();
        };
        all.setOnClickListener(change);invert.setOnClickListener(change);
        more.setOnClickListener(v->{dialog.dismiss();next.run();});
        ok.setOnClickListener(v->{dialog.dismiss();accept.accept(checks);});
    }
    private void multi(){
        boolean[] selected=chosenParts.clone();
        java.util.function.Consumer<boolean[]> add=parts->formats(types->{
            JSONArray jobs=new JSONArray();
            for(int i=0;i<parts.length;i++)if(parts[i])for(int k=0;k<types.length;k++)
                if(types[k] && (k!=3||jobsForCover(jobs)==0))jobs.put(job(i,qn(),DownloadService.KEYS[k]));
            enqueue(jobs);
        });
        if(selected.length==1){add.accept(selected);return;}
        pickParts(b->{applyParts(b,true);add.accept(b);});
    }
    private static int jobsForCover(JSONArray jobs){
        for(int i=0;i<jobs.length();i++)if(jobs.optJSONObject(i).optString("mode").equals("cover"))return 1;
        return 0;
    }
    private void captionPicker(){
        choose("字幕与弹幕",new String[]{"选择字幕语言并预览","弹幕 XML","弹幕 ASS","弹幕 JSON","弹幕 SRT"},i->{
            if(i>0){enqueue(new JSONArray().put(job(part,qn(),DownloadService.KEYS[i+3])));return;}
            JSONObject base=job(part,qn(),"sub");
            fetch("字幕语言",()->Catalog.subtitles(base),a->{
                if(a.length()==0){toast("暂无字幕，请检查登录状态");return;}
                String[] labels=new String[a.length()];
                for(int j=0;j<a.length();j++)labels[j]=a.getJSONObject(j).optString("lan_doc");
                choose("选择字幕",labels,k->{
                    JSONObject sel=a.optJSONObject(k);
                    val(base,"lang",sel.optString("lan"));
                    fetch("字幕预览",()->Captions.body(sel),rows->{
                        String preview=Captions.srt(rows);
                        new AlertDialog.Builder(this).setTitle(labels[k]+" · "+rows.length()+" 条").setMessage(preview.substring(0,Math.min(16000,preview.length())))
                            .setNegativeButton("返回",null).setPositiveButton("保存 SRT",(d,v)->enqueue(new JSONArray().put(base)))
                            .setNeutralButton("保存 JSON",(d,v)->enqueue(new JSONArray().put(val(base,"mode","subjson")))).show();
                    });
                });
            });
        });
    }
    private void sendLinks(Collection<String> links){
        formats(types->{
            JSONArray jobs=new JSONArray();
            for(String link:links)for(int i=0;i<types.length;i++)if(types[i]){
                JSONObject j=item("resolve",link);
                val(j,"link",link);val(j,"qn",prefs.getInt("qn",64));val(j,"target",DownloadService.KEYS[i]);jobs.put(j);
            }
            enqueue(jobs);
        });
    }
    private void batchInput(){
        prompt("批量链接","每行一个链接，重复项自动合并",true,this::batch);
    }
    private void batch(String value){
        LinkedHashSet<String> links=new LinkedHashSet<>();
        for(String line:value.split("\\r?\\n")){
            try{
                VideoLink v=VideoLink.parse(line);
                links.add(v.shortUrl!=null?v.shortUrl.toString():v.code+(v.page>1?"?p="+v.page:""));
            }catch(Exception ignored){}
        }
        if(links.isEmpty()){toast("没有识别出视频链接");return;}
        String[] labels=links.toArray(new String[0]);
        boolean[] chosen=new boolean[labels.length];Arrays.fill(chosen,true);
        selectMany("已识别 "+labels.length+" 条链接",labels,chosen,b->{
            ArrayList<String> q=new ArrayList<>();for(int i=0;i<b.length;i++)if(b[i])q.add(labels[i]);sendLinks(q);
        });
    }

    private String id(String s,String pattern) {
        if(s.matches("[1-9][0-9]{0,17}"))return s;
        java.util.regex.Matcher m=java.util.regex.Pattern.compile(pattern,java.util.regex.Pattern.CASE_INSENSITIVE).matcher(s);
        return m.find()?m.group(1):"";
    }
    private void jump(String s){tab(false);input.setText(s);parse();}
    private boolean route(String s) {
        if(s.contains("\n")){
            int count=0;
            for(String row:s.split("\n"))try{VideoLink.parse(row);count++;}catch(Exception ignored){}
            if(count>1){batch(s);return true;}
        }
        String space=id(s,"space\\.bilibili\\.com/([0-9]+)");
        if(!space.isEmpty() && s.contains("space.bilibili.com")){browse(space,false,1);return true;}
        String room=id(s,"live\\.bilibili\\.com/(?:blanc/)?([0-9]+)");
        if(!room.isEmpty() && s.contains("live.bilibili.com")){openRoom(room);return true;}
        String sid=id(s,"(?:^|/)(?:au)([0-9]+)");
        if(!sid.isEmpty()&&s.toLowerCase(Locale.ROOT).contains("au")){openSong(sid);return true;}
        return false;
    }
    private void spaceInput(){prompt("UP 主空间","UID 或空间主页链接",false,s->browse(id(s,"space\\.bilibili\\.com/([0-9]+)"),false,1));}
    private void folders(){
        fetch("我的收藏夹",Catalog::folders,list->{
            String[] labels=new String[list.length()];
            for(int i=0;i<labels.length;i++)labels[i]=list.getJSONObject(i).optString("title")+" · "+list.getJSONObject(i).optInt("media_count");
            if(labels.length==0){toast("暂无收藏夹");return;}
            List<String> images=new ArrayList<>();
            for(int n=0;n<labels.length;n++)images.add(picture(list.optJSONObject(n)));
            chooseImage("我的收藏夹",labels,images,false,i->browse(list.optJSONObject(i).optString("id"),true,1));
        });
    }
    private void browse(String id,boolean fav,int pn){
        if(id.isEmpty()){toast("请检查编号或链接");return;}
        new Browser(id,fav).load(pn);
    }
    private final class Browser {
        final String id;
        final boolean fav;
        final VideoPages pages=new VideoPages();
        final LinkedHashSet<String> selected=new LinkedHashSet<>();
        Browser(String id,boolean fav){this.id=id;this.fav=fav;}
        void load(int pn){
            fetch(fav?"收藏夹":"UP 主空间",()->Catalog.videos(id,fav,pn,null),list->{
                if(pages.append(list))show(pn);else toast("没有可用视频");
            });
        }
        void loadAll(){
            AlertDialog progress=new AlertDialog.Builder(MainActivity.this).setTitle("加载全部")
                .setMessage("正在读取视频列表").setNegativeButton("停止并查看",null).show();
            progress.setOnDismissListener(d->{
                if(!isFinishing()&&!isDestroyed())show(0);
            });
            readNext(progress);
        }
        boolean visible(AlertDialog progress){return !isFinishing()&&!isDestroyed()&&progress.isShowing();}
        void readNext(AlertDialog progress){
            if(!visible(progress))return;
            if(!pages.more){progress.dismiss();return;}
            int pn=pages.size()+1;
            String cursor=pages.cursor();
            progress.setMessage("已读取 "+pages.all.size()+" 个视频，正在加载第 "+pn+" 页");
            network.execute(()->{
                try{
                    VideoPages.Page part=Catalog.videos(id,fav,pn,cursor);
                    handler.post(()->{
                        if(!visible(progress))return;
                        pages.append(part);
                        if(!pages.more)progress.dismiss();
                        else handler.postDelayed(()->readNext(progress),900);
                    });
                }catch(Exception e){
                    handler.post(()->{
                        if(!visible(progress))return;
                        String msg=BiliApi.friendly(e);
                        Diagnostics.add(MainActivity.this,"第 "+pn+" 页 · "+msg);
                        progress.setMessage("第 "+pn+" 页未能加载。已保留 "+pages.all.size()+" 个视频。\n"+msg);
                        progress.getButton(-2).setText("查看已加载");
                    });
                }
            });
        }
        void show(int pn){
            Map<String,String> list=pages.items(pn);
            List<String> titles=new ArrayList<>(list.values()),links=new ArrayList<>(list.keySet());
            LinearLayout panel=box(false);
            panel.setPadding(dp(16),dp(6),dp(16),0);
            EditText keyword=new EditText(MainActivity.this);
            keyword.setHint("搜索列表标题或视频编号");keyword.setSingleLine();keyword.setTextSize(14);row(panel,keyword,0);
            GridView rows=videoGrid(Math.min(640,getResources().getConfiguration().screenWidthDp-48));
            int h=getResources().getConfiguration().screenHeightDp;
            put(panel,rows,FULL,Math.max(92,Math.min(395,h-320)),0,0);
            LinearLayout controls=box(true);
            TextView back=action("上一页",0,BLUE,LIGHT,null),next=action("下一页",0,BLUE,LIGHT,null);
            TextView all=action(pn==0?"继续加载":"加载全部",0,BLUE,LIGHT,null);
            put(controls,back,0,42,0,1);gap(controls,6);
            put(controls,all,0,42,0,1.3f);gap(controls,6);
            put(controls,next,0,42,0,1);row(panel,controls,5);
            back.setEnabled(pn==0 || pn>1);
            if(pn==0)back.setText("分页查看");
            next.setEnabled(pn!=0&&(pn<pages.size()||pages.more));
            if(pn==0)next.setVisibility(View.GONE);
            if(pn==0&&!pages.more)all.setVisibility(View.GONE);
            if(!back.isEnabled())back.setAlpha(.45f);
            if(!next.isEnabled())next.setAlpha(.45f);
            String label=pn==0?"已加载 "+links.size()+" 条":"第 "+pn+" 页";
            AlertDialog d=new AlertDialog.Builder(MainActivity.this).setTitle((fav?"收藏夹":"UP 主空间")+" · "+label)
                .setView(panel).setNegativeButton("关闭",null).setNeutralButton(pn==0?"全选结果":"全选本页",null).setPositiveButton("下载",null).show();
            all.setOnClickListener(v->{d.dismiss();if(pages.more)loadAll();else show(0);});
            List<String> shown=new ArrayList<>();
            Runnable count=()->{
                d.getButton(-1).setText("下载 ("+selected.size()+")");
                d.getButton(-1).setEnabled(!selected.isEmpty());
                d.getButton(-3).setEnabled(!shown.isEmpty());
                d.getButton(-3).setText(!shown.isEmpty()&&selected.containsAll(shown)?"取消全选":pn==0?"全选结果":"全选本页");
            };
            Runnable reload=()->{
                shown.clear();
                List<String> filtered=new ArrayList<>();
                String key=keyword.getText().toString().trim().toLowerCase(Locale.ROOT);
                for(int i=0;i<links.size();i++)if((titles.get(i)+links.get(i)).toLowerCase(Locale.ROOT).contains(key)){
                    shown.add(links.get(i));filtered.add(titles.get(i));
                }
                rows.clearChoices();
                List<String> images=new ArrayList<>();
                for(String id:shown)images.add(pages.covers.get(id));
                rows.setAdapter(cardAdapter(filtered,images,null,null));
                for(int i=0;i<shown.size();i++)rows.setItemChecked(i,selected.contains(shown.get(i)));
                count.run();
            };
            reload.run();
            keyword.addTextChangedListener(new TextWatcher(){
                public void beforeTextChanged(CharSequence s,int a,int b,int c){}
                public void onTextChanged(CharSequence s,int a,int b,int c){reload.run();}
                public void afterTextChanged(Editable e){}
            });
            rows.setOnItemLongClickListener((parent,view,pos,i)->previewImage(
                    list.get(shown.get(pos)),pages.covers.get(shown.get(pos))));
            rows.setOnItemClickListener((parent,view,pos,i)->{
                if(rows.isItemChecked(pos))selected.add(shown.get(pos));else selected.remove(shown.get(pos));count.run();
            });
            d.getButton(-3).setOnClickListener(v->{
                if(selected.containsAll(shown))selected.removeAll(shown);else selected.addAll(shown);reload.run();
            });
            d.getButton(-1).setOnClickListener(v->{
                if(selected.isEmpty()){toast("请勾选视频");return;}
                d.dismiss();sendLinks(selected);
            });
            back.setOnClickListener(v->{d.dismiss();show(pn==0?1:pn-1);});
            next.setOnClickListener(v->{
                if(pn<pages.size()){d.dismiss();show(pn+1);return;}
                String cursor=pages.cursor();
                fetch("加载下一页",()->Catalog.videos(id,fav,pn+1,cursor),part->{
                    if(!pages.append(part)){toast("没有更多视频");next.setEnabled(false);next.setAlpha(.45f);return;}
                    d.dismiss();show(pn+1);
                });
            });
        }
    }
    private void collection(){
        JSONArray sections=data.optJSONObject("ugc_season").optJSONArray("sections");
        if(sections==null){toast("暂无合集列表");return;}
        LinkedHashMap<String,String> videos=new LinkedHashMap<>();
        Map<String,String> covers=new HashMap<>();
        for(int i=0;i<sections.length();i++){
            JSONArray eps=sections.optJSONObject(i).optJSONArray("episodes");
            if(eps==null) continue;
            for(int j=0;j<eps.length();j++){
                JSONObject ep=eps.optJSONObject(j);
                if(ep==null)continue;
                String bv=ep.optString("bvid");
                if(!bv.isEmpty()){
                    videos.put(bv,ep.optString("title",bv));
                    String cover=picture(ep.optJSONObject("arc"));covers.put(bv,cover.isEmpty()?picture(ep):cover);
                }
            }
        }
        List<String> ids=new ArrayList<>(videos.keySet());
        boolean[] checked=new boolean[ids.size()];
        if(ids.contains(data.optString("bvid")))checked[ids.indexOf(data.optString("bvid"))]=true;
        List<String> urls=new ArrayList<>();for(String id:ids)urls.add(covers.get(id));
        selectVideos("视频合集",videos.values().toArray(new String[0]),urls,checked,b->{
            List<String> links=new ArrayList<>();for(int i=0;i<b.length;i++)if(b[i])links.add(ids.get(i));
            sendLinks(links);
        });
    }
    private void openSong(String sid){
        if(sid.isEmpty()){toast("请输入音频 AU 号");return;}
        fetch("音频解析",()->Catalog.song(sid),song->{
            String title=song.optString("title","AU"+sid);
            choose(title,new String[]{"高音质 · M4A","标准音质 · M4A","流畅音质 · M4A","保存歌词 · LRC"},q->{
                if(q==3){enqueue(new JSONArray().put(val(item("lyrics",title),"sid",sid)));return;}
                JSONObject j=item("song",title);val(j,"sid",sid);val(j,"quality",2-q);enqueue(new JSONArray().put(j));
            });
        });
    }
    private void openRoom(String room){
        if(room.isEmpty()){toast("请输入房间号或直播链接");return;}
        fetch("直播间",()->Catalog.room(room),d->{
            String title=d.optString("title","直播间");
            boolean live=d.optInt("live_status")==1;
            AlertDialog.Builder b=new AlertDialog.Builder(this).setTitle(title).setMessage(live?"正在直播，录制结束后保存为 MP4":"当前未开播")
                    .setNeutralButton("查看回放",(dialog,i)->replays(d.optString("uid"),1)).setNegativeButton("返回",null);
            if(live)b.setPositiveButton("开始录制",(dialog,i)->enqueue(new JSONArray().put(val(item("record",title),"room",d.optLong("room_id")))));
            b.show();
        });
    }
    private void replays(String uid,int pn){
        if(uid.isEmpty()){toast("请输入主播 UID");return;}
        fetch("直播回放",()->Catalog.replay(uid,pn),a->{
            if(a.length()==0){toast("没有可用回放");return;}
            String[] titles=new String[a.length()];
            List<String> images=new ArrayList<>();
            for(int i=0;i<a.length();i++){
                JSONObject live=a.getJSONObject(i).getJSONObject("live_info");
                titles[i]=live.optString("title","回放");images.add(picture(live));
            }
            selectVideos("回放 · 第 "+pn+" 页",titles,images,new boolean[titles.length],b->{
                JSONArray jobs=new JSONArray();int missing=0;
                for(int i=0;i<b.length;i++)if(b[i]){
                    JSONObject video=a.optJSONObject(i).optJSONObject("video_info");
                    if(video==null||video.optString("download_url").isEmpty()){missing++;continue;}
                    jobs.put(val(item("replay",titles[i]),"url",video.optString("download_url")));
                }
                if(missing>0)toast(missing+" 条回放未提供下载地址");
                if(jobs.length()>0)enqueue(jobs);
            },()->replays(uid,pn+1),null);
        });
    }
    private final PreviewImages previews=new PreviewImages();
    private static String picture(JSONObject o){
        if(o!=null)for(String key:new String[]{"cover","pic","first_frame","url","cover_url","coverUrl","music_cover","image","face"}){
            String url=o.optString(key,"");
            if(url.startsWith("//")||url.startsWith("http://")||url.startsWith("https://")){
                try{return BiliApi.asset(url,true).toString();}catch(java.io.IOException ignored){}
            }
        }
        return "";
    }
    private final class PictureRow extends LinearLayout {
        final ImageView thumb;
        final TextView label;
        PictureRow(boolean square){
            super(MainActivity.this);setGravity(Gravity.CENTER_VERTICAL);
            setPadding(dp(14),dp(8),dp(12),dp(8));
            thumb=new ImageView(MainActivity.this);thumb.setBackground(shape(FIELD,4));
            put(this,thumb,square?48:74,48,0,0);gap(this,11);
            label=text("",14,INK,false);label.setMaxLines(2);label.setEllipsize(TextUtils.TruncateAt.END);
            put(this,label,0,WRAP,0,1);
            TextView mark=text("›",22,MUTED,true);mark.setGravity(Gravity.CENTER);
            gap(this,6);put(this,mark,20,20,0,0);
        }
    }
    private BaseAdapter pictures(List<String> labels,List<String> urls,boolean square){
        return new BaseAdapter(){
            public int getCount(){return labels.size();}
            public Object getItem(int pos){return labels.get(pos);}
            public long getItemId(int pos){return pos;}
            public View getView(int pos,View recycled,ViewGroup parent){
                PictureRow r=recycled instanceof PictureRow?(PictureRow)recycled:new PictureRow(square);
                r.label.setText(labels.get(pos));
                String url=urls.get(pos);
                r.thumb.setVisibility(url==null||url.isEmpty()?View.GONE:View.VISIBLE);
                previews.bind(r.thumb,url,false);
                return r;
            }
        };
    }
    private ListView imageList(){
        ListView list=new ListView(this);
        list.setBackgroundColor(WHITE);list.setDivider(new ColorDrawable(FIELD));list.setDividerHeight(dp(1));
        return list;
    }
    private void chooseImage(String title,String[] labels,List<String> urls,boolean square,Pick pick){
        if(labels.length==0){toast("暂无可用内容");return;}
        ListView list=imageList();
        list.setAdapter(pictures(Arrays.asList(labels),urls,square));
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle(title).setView(list).setNegativeButton("关闭",null).show();
        list.setOnItemClickListener((v,cell,pos,id)->{dialog.dismiss();pick.take(pos);});
        list.setOnItemLongClickListener((v,cell,pos,id)->previewImage(labels[pos],urls.get(pos)));
    }
    private boolean previewImage(String name,String url){
        if(url==null||url.isEmpty())return false;
        ImageView image=new ImageView(this);
        image.setAdjustViewBounds(true);image.setMinimumHeight(dp(170));
        image.setMaxHeight(getResources().getDisplayMetrics().heightPixels*2/3);
        previews.bind(image,url,true);
        new AlertDialog.Builder(this).setTitle(name).setView(image).setNegativeButton("关闭",null).show();
        return true;
    }
    private void emojis(){fetch("表情包",Catalog::emoji,this::emojiPacks);}
    private void emojiPacks(JSONArray packs){
        if(packs.length()==0){toast("账号暂无可用表情包");return;}
        List<String> urls=new ArrayList<>();
        String[] names=new String[packs.length()];
        for(int i=0;i<packs.length();i++){
            JSONObject pack=packs.optJSONObject(i);
            String url=picture(pack);
            JSONArray entries=pack==null?null:pack.optJSONArray("emote");
            if(url.isEmpty()&&entries!=null)for(int n=0;n<entries.length()&&url.isEmpty();n++)url=picture(entries.optJSONObject(n));
            urls.add(url);
            names[i]=(pack==null?"表情包":pack.optString("text","表情包 "+(i+1)))+(entries==null?"":"  ·  "+entries.length()+" 个");
        }
        chooseImage("选择表情包",names,urls,true,index->{
            JSONObject pack=packs.optJSONObject(index);
            JSONArray items=pack==null?null:pack.optJSONArray("emote");
            List<String> labels=new ArrayList<>(),images=new ArrayList<>();
            if(items!=null)for(int i=0;i<items.length();i++){
                JSONObject item=items.optJSONObject(i);
                String url=picture(item);if(url.isEmpty())continue;
                labels.add(item.optString("text","表情 "+(i+1)));images.add(url);
            }
            if(images.isEmpty()){toast("此分组没有可保存的图片");emojiPacks(packs);return;}
            emojiGrid(packs,names[index],labels,images);
        });
    }
    private void emojiGrid(JSONArray packs,String title,List<String> names,List<String> urls){
        Set<Integer> selected=new LinkedHashSet<>();
        GridView grid=new GridView(this);
        grid.setBackgroundColor(WHITE);grid.setPadding(dp(10),dp(8),dp(10),dp(8));
        grid.setNumColumns(GridView.AUTO_FIT);grid.setColumnWidth(dp(80));
        grid.setHorizontalSpacing(dp(6));grid.setVerticalSpacing(dp(6));
        BaseAdapter cells=new BaseAdapter(){
            public int getCount(){return urls.size();}
            public Object getItem(int p){return names.get(p);}
            public long getItemId(int p){return p;}
            public View getView(int p,View recycled,ViewGroup parent){
                LinearLayout cell=(LinearLayout)recycled;
                if(cell==null){
                    cell=box(false);cell.setPadding(dp(4),dp(7),dp(4),dp(6));
                    put(cell,new ImageView(MainActivity.this),FULL,62,0,0);
                    TextView t=text("",12,INK,false);t.setSingleLine();t.setEllipsize(TextUtils.TruncateAt.END);
                    t.setGravity(Gravity.CENTER);row(cell,t,5);
                }
                boolean on=selected.contains(p);
                GradientDrawable bg=shape(on?LIGHT:FIELD,5);
                if(on)bg.setStroke(dp(2),BLUE);cell.setBackground(bg);
                previews.bind((ImageView)cell.getChildAt(0),urls.get(p),false);
                ((TextView)cell.getChildAt(1)).setText((on?"✓ ":"")+names.get(p));return cell;
            }
        };
        grid.setAdapter(cells);
        LinearLayout panel=box(false);panel.setBackgroundColor(WHITE);
        TextView hint=text("点选表情，长按查看大图",13,MUTED,false);
        hint.setPadding(dp(18),dp(10),0,dp(6));row(panel,hint,0);
        put(panel,grid,FULL,Math.max(132,Math.min(430,getResources().getConfiguration().screenHeightDp-250)),0,0);
        AlertDialog dialog=new AlertDialog.Builder(this).setTitle(title).setView(panel)
            .setNegativeButton("返回",(d,i)->emojiPacks(packs)).setNeutralButton("全选",null)
            .setPositiveButton("下载",null).show();
        Runnable update=()->{
            cells.notifyDataSetChanged();dialog.getButton(-1).setEnabled(!selected.isEmpty());
            dialog.getButton(-1).setText("下载 ("+selected.size()+")");
            dialog.getButton(-3).setText(selected.size()==urls.size()?"取消全选":"全选");
        };
        grid.setOnItemClickListener((g,v,i,id)->{if(!selected.add(i))selected.remove(i);update.run();});
        grid.setOnItemLongClickListener((g,v,i,id)->previewImage(names.get(i),urls.get(i)));
        dialog.getButton(-3).setOnClickListener(v->{
            if(selected.size()==urls.size())selected.clear();else for(int i=0;i<urls.size();i++)selected.add(i);
            update.run();
        });
        dialog.getButton(-1).setOnClickListener(v->{
            JSONArray jobs=new JSONArray();
            for(int i:selected)jobs.put(val(item("emoji",names.get(i)),"pic",urls.get(i)));
            dialog.dismiss();enqueue(jobs);
        });
        update.run();
    }
    private static final class Tool {
        final String id,title,detail,keywords;
        final int icon,color;
        final Runnable run;
        Tool(String id,String title,String detail,String keywords,int icon,int color,Runnable run){
            this.id=id;this.title=title;this.detail=detail;
            this.keywords=(title+detail+keywords).toLowerCase(Locale.ROOT);
            this.icon=icon;this.color=color;this.run=run;
        }
    }
    private void tools(){new Toolbox().show();}
    private final class Toolbox {
        final int violet=0xff7554d9,teal=0xff008d80,orange=0xffcc691b,rose=0xffd54574;
        final List<Tool> list=new ArrayList<>();
        int liveStart,localStart;
        final LinkedHashSet<String> pinned=new LinkedHashSet<>();
        final LinearLayout panel=box(false),tabs=box(true);
        final EditText search=new EditText(MainActivity.this);
        int filter=0;
        final String defaults="favorites,batch,space,offline";

        Toolbox(){
            list.add(new Tool("favorites","收藏夹","跨页选取视频","收藏夹批量下载",R.drawable.ic_star,orange,MainActivity.this::folders));
            list.add(new Tool("batch","批量链接","每行一条链接","粘贴多个视频下载",R.drawable.ic_batch,BLUE,MainActivity.this::batchInput));
            list.add(new Tool("space","UP 主空间","按 UID 或主页","作者投稿批量下载up主",R.drawable.ic_person,violet,MainActivity.this::spaceInput));
            list.add(new Tool("all","综合下载","按分集选内容","批量视频音频分P下载",R.drawable.ic_video,violet,()->extra("all")));
            list.add(new Tool("series","番剧课程","剧集与课堂","ep ss md 动画",R.drawable.ic_play,BLUE,
                ()->prompt("番剧与课程","EP、SS、MD 号或详情页链接",false,MainActivity.this::jump)));
            list.add(new Tool("cover","封面下载","保存原图","图片视频",R.drawable.ic_photo,teal,()->extra("cover")));
            list.add(new Tool("comments","弹幕解析","筛选与导出","xml ass srt json 下载",R.drawable.ic_chat,violet,()->extra("comments")));
            list.add(new Tool("sub","字幕解析","选语言和格式","srt json 下载",R.drawable.ic_subtitle,orange,()->extra("sub")));
            list.add(new Tool("emoji","表情包","批量保存表情","下载图片",R.drawable.ic_smile,rose,MainActivity.this::emojis));
            liveStart=list.size();
            list.add(new Tool("live","直播录制","房间号或链接","直播间录像",R.drawable.ic_live,rose,
                ()->prompt("直播录制","直播间链接或房间号",false,s->openRoom(id(s,"live\\.bilibili\\.com/(?:blanc/)?([0-9]+)")))));
            list.add(new Tool("replay","直播回放","按主播 UID 查找","录像空间",R.drawable.ic_clock,BLUE,
                ()->prompt("直播回放","主播 UID 或空间链接",false,s->replays(id(s,"space\\.bilibili\\.com/([0-9]+)"),1))));
            list.add(new Tool("song","音频解析","AU 号或链接","音乐下载歌词",R.drawable.ic_music,violet,
                ()->prompt("音频解析","音频链接或 AU 号",false,s->openSong(id(s,"au([0-9]+)")))));
            list.add(new Tool("chart","音乐榜单","按期查看排行","歌曲排行榜",R.drawable.ic_chart,teal,MainActivity.this::chart));
            localStart=list.size();
            list.add(new Tool("offline","缓存导入","浏览离线视频","导入哔哩哔哩本地缓存 离线视频 Android/data media m4s Shizuku",R.drawable.ic_download,teal,MainActivity.this::offline));
            String[] ids={"extract","remux","encode","mux","embed","thumb","convert","metadata"};
            String[] tips={"视频转音频","更换视频容器","分辨率与码率","合成一个文件","嵌入 SRT 字幕","保存首帧图片","更换弹幕格式","标题与作者"};
            String[] keys={"m4a flac wav ac3","mp4 mkv mov avi flv webm","压缩 帧率 h264 h265 av1","合并音视频 混流","合并字幕","截图封面","xml ass srt json","元数据 标签"};
            int[] icons={R.drawable.ic_music,R.drawable.ic_swap,R.drawable.ic_resize,R.drawable.ic_merge,
                    R.drawable.ic_subtitle,R.drawable.ic_photo,R.drawable.ic_chat,R.drawable.ic_edit};
            int[] colors={violet,BLUE,teal,orange,rose,BLUE,violet,teal};
            for(int i=0;i<operations.length;i++){
                int n=i;
                list.add(new Tool(ids[i],operations[i],tips[i],keys[i],icons[i],colors[i],()->operation(n)));
            }
            for(String key:prefs.getString("toolPins",defaults).split(",")){
                for(Tool t:list)if(t.id.equals(key)&&pinned.size()<4)pinned.add(key);
            }
        }
        void show(){
            LinearLayout bar=box(true);bar.setBackground(shape(WHITE,5));
            bar.setPadding(dp(13),0,dp(4),0);
            search.setHint("搜索工具、格式或功能");
            search.setTextColor(INK);search.setHintTextColor(MUTED);search.setTextSize(14);
            search.setBackground(null);search.setSingleLine();search.setPadding(0,0,0,0);
            search.setCompoundDrawables(glyph(R.drawable.ic_search,MUTED,19),null,null,null);
            search.setCompoundDrawablePadding(dp(9));search.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
            search.setOnEditorActionListener((v,action,event)->{hideKeyboard();return true;});
            put(bar,search,0,46,0,1);
            TextView clear=action("",0,MUTED,0,v->search.setText(""));
            clear.setCompoundDrawables(glyph(R.drawable.ic_clear,MUTED,18),null,null,null);
            clear.setVisibility(View.GONE);clear.setContentDescription("清空搜索");
            put(bar,clear,44,44,0,0);row(extras,bar,0);
            row(extras,tabs,12);row(extras,panel,0);
            search.addTextChangedListener(new TextWatcher(){
                public void beforeTextChanged(CharSequence s,int start,int count,int after){}
                public void afterTextChanged(Editable s){}
                public void onTextChanged(CharSequence s,int start,int before,int count){
                    clear.setVisibility(s.length()==0?View.GONE:View.VISIBLE);
                    render();scroll.scrollTo(0,0);
                }
            });
            chooseTab(0);
        }
        void chooseTab(int n){
            filter=n;tabs.removeAllViews();
            String[] labels={"全部工具","在线解析","本地处理"};
            for(int i=0;i<labels.length;i++){
                int k=i;
                if(i>0)gap(tabs,6);
                TextView tab=action(labels[i],0,i==n?Color.WHITE:MUTED,i==n?BLUE:WHITE,v->{
                    search.clearFocus();hideKeyboard();chooseTab(k);scroll.scrollTo(0,0);
                });
                tab.setPadding(dp(2),0,dp(2),0);tab.setTextSize(14);tab.setSelected(i==n);
                put(tabs,tab,0,41,0,1);
            }
            render();
        }
        void render(){
            panel.removeAllViews();
            String key=search.getText().toString().trim().toLowerCase(Locale.ROOT);
            boolean shortcuts=filter==0&&key.isEmpty();
            if(shortcuts)shortcuts();
            int count=0;
            String[] headers={"视频与附件","直播与音乐","本地视频工具"};
            for(int section=0;section<3;section++){
                if((filter==1&&section==2)||(filter==2&&section!=2))continue;
                List<Tool> matches=new ArrayList<>();
                for(int i=0;i<list.size();i++){
                    Tool t=list.get(i);
                    if((i<liveStart?0:i<localStart?1:2)!=section || (shortcuts&&pinned.contains(t.id)))continue;
                    if(key.isEmpty()||t.keywords.contains(key)||headers[section].contains(key))matches.add(t);
                }
                if(matches.isEmpty())continue;
                row(panel,text(headers[section],16,INK,true),19);
                count+=matches.size();tiles(matches);
            }
            if(count==0){
                TextView empty=text("没有找到匹配的工具",16,INK,true);empty.setGravity(Gravity.CENTER);row(panel,empty,46);
                row(panel,action("查看全部工具",0,BLUE,LIGHT,v->{search.setText("");search.clearFocus();hideKeyboard();chooseTab(0);}),16);
            }
        }
        void pickTool(Tool t){
            hideKeyboard();search.clearFocus();t.run.run();
        }
        ImageView icon(Tool t,int size){
            boolean dark=WHITE!=Color.WHITE;
            int color=dark?android.graphics.Color.rgb((Color.red(t.color)+255)/2,(Color.green(t.color)+255)/2,(Color.blue(t.color)+255)/2):t.color;
            ImageView image=new ImageView(MainActivity.this);image.setImageDrawable(glyph(t.icon,color,size));
            image.setBackground(shape((color&0xffffff)|(dark?0x2a000000:0x16000000),5));
            image.setPadding(dp(7),dp(7),dp(7),dp(7));return image;
        }
        void shortcuts(){
            LinearLayout heading=box(true);put(heading,text("常用工具",16,INK,true),0,WRAP,0,1);
            TextView edit=action("自定义",0,BLUE,0,v->customize());
            edit.setTextSize(13);edit.setPadding(dp(12),0,dp(2),0);
            edit.setCompoundDrawables(glyph(R.drawable.ic_edit,edit.getCurrentTextColor(),15),null,null,null);
            edit.setCompoundDrawablePadding(dp(5));put(heading,edit,WRAP,40,0,0);row(panel,heading,6);
            LinearLayout line=box(true);line.setBackground(shape(WHITE,5));
            line.setPadding(dp(4),dp(12),dp(4),dp(12));row(panel,line,1);
            for(String pin:pinned)for(Tool t:list)if(pin.equals(t.id)){
                LinearLayout cell=box(false);cell.setGravity(Gravity.CENTER);cell.setBackground(tap(0,4));
                put(cell,icon(t,23),38,38,0,0);
                TextView label=text(t.title,13,INK,false);label.setGravity(Gravity.CENTER);row(cell,label,7);
                cell.setOnClickListener(v->pickTool(t));cell.setOnLongClickListener(v->{customize();return true;});
                put(line,cell,0,WRAP,0,1);
            }
        }
        void customize(){
            LinkedHashSet<String> draft=new LinkedHashSet<>(pinned);
            String[] names=new String[list.size()];boolean[] checks=new boolean[list.size()];
            for(int i=0;i<list.size();i++){names[i]=list.get(i).title;checks[i]=draft.contains(list.get(i).id);}
            AlertDialog dialog=new AlertDialog.Builder(MainActivity.this).setTitle("常用工具（最多 4 项）")
                .setMultiChoiceItems(names,checks,(d,i,on)->{
                    String key=list.get(i).id;
                    if(!on)draft.remove(key);
                    else if(draft.size()<4)draft.add(key);
                    else{((AlertDialog)d).getListView().setItemChecked(i,false);checks[i]=false;toast("请先取消一项再添加");}
                }).setNeutralButton("恢复默认",(d,i)->savePins(defaults))
                .setNegativeButton("取消",null).setPositiveButton("保存",null).show();
            dialog.getButton(-1).setOnClickListener(v->{
                if(draft.isEmpty()){toast("请至少选择一项");return;}
                savePins(TextUtils.join(",",draft));dialog.dismiss();
            });
        }
        void savePins(String value){
            prefs.edit().putString("toolPins",value).apply();
            pinned.clear();Collections.addAll(pinned,value.split(","));render();
        }
        void tiles(List<Tool> items){
            int width=getResources().getConfiguration().screenWidthDp-(rail?75:0);
            float scale=getResources().getConfiguration().fontScale;
            int columns=width/scale<342?1:width/scale>=560?3:2;
            LinearLayout line=null;
            for(int i=0;i<items.size();i++){
                Tool t=items.get(i);
                if(i%columns==0){line=box(true);row(panel,line,9);}else gap(line,9);
                LinearLayout tile=box(true);tile.setPadding(dp(10),dp(10),dp(6),dp(10));
                tile.setBackground(tap(WHITE,5));tile.setMinimumHeight(dp(69));
                put(tile,icon(t,19),33,33,0,0);gap(tile,9);
                LinearLayout labels=box(false);
                row(labels,text(t.title,14,INK,true),0);row(labels,text(t.detail,12,MUTED,false),4);
                put(tile,labels,0,WRAP,0,1);
                tile.setOnClickListener(v->pickTool(t));put(line,tile,0,WRAP,0,1);
            }

        }
    }
    static final String[] operations={"提取音频","转换封装格式","缩放与转码","合并视频和音频","添加字幕轨道","提取首帧","转换弹幕文件","编辑媒体信息"};
    private void videoTools(){choose("本地视频工具",operations,this::operation);}
    private void operation(int n){
        local=val(item("local",operations[n]+"_"+System.currentTimeMillis()),"action",new String[]{"extract","remux","encode","mux","embed","thumb","comments","metadata"}[n]);
        if(n==6){choose("转换为",new String[]{"XML","ASS","SRT","JSON"},i->{
            val(local,"format",new String[]{"xml","ass","srt","json"}[i]);
            toast("请选择 XML、ASS、SRT 或 JSON 弹幕文件");pick("*/*",40);
        });return;}
        if(n==1){
            String[] formats={"mp4","mkv","mov","avi","flv","webm"};
            choose("输出格式",formats,i->{val(local,"format",formats[i]);pick("video/*",40);});
        }else if(n==0||n==2||n==7)parameters(n);
        else pick("video/*",40);
    }
    private Spinner field(LinearLayout form,String title,String[] values,int selection){
        TextView name=text(title,14,0xff46516a,true);row(form,name,12);
        Spinner control=new Spinner(this);
        control.setAdapter(new ArrayAdapter<>(this,android.R.layout.simple_spinner_dropdown_item,values));
        control.setSelection(selection);put(form,control,FULL,44,0,0);return control;
    }
    private void parameters(int mode){
        ScrollView wrap=new ScrollView(this);
        LinearLayout form=box(false);wrap.addView(form);
        form.setPadding(dp(18),0,dp(18),dp(12));
        AlertDialog.Builder dialog=new AlertDialog.Builder(this).setTitle(operations[mode]).setView(wrap).setNegativeButton("返回",null);
        if(mode==2){
            String[] codecs=AndroidEncoder.supported();
            String[] labels=new String[codecs.length];
            for(int i=0;i<labels.length;i++)labels[i]=AndroidEncoder.label(codecs[i]);
            Spinner codec=field(form,"编码器",labels,0);
            Spinner width=field(form,"最大宽度（像素）",new String[]{"3840","2560","1920","1280","854","640"},3);
            Spinner fps=field(form,"帧率",new String[]{"24","25","30","50","60","90","120","144"},2);
            Spinner rate=field(form,"视频码率",new String[]{"800k","1200k","2500k","5000k","8000k","16000k","30000k"},2);
            Spinner audio=field(form,"音频码率",new String[]{"96k","128k","192k","256k","320k"},2);
            dialog.setPositiveButton("选择视频",(d,w)->{
                val(local,"encoder",codecs[codec.getSelectedItemPosition()]);
                val(local,"width",width.getSelectedItem());val(local,"fps",fps.getSelectedItem());
                val(local,"bitrate",rate.getSelectedItem());val(local,"audioRate",audio.getSelectedItem());
                pick("video/*",40);
            });
        }else if(mode==0){
            Spinner fmt=field(form,"音频格式",new String[]{"m4a","flac","wav","ac3"},0);
            Spinner rate=field(form,"AAC / AC3 码率",new String[]{"96k","128k","192k","256k","320k"},2);
            Spinner sample=field(form,"采样率（Hz）",new String[]{"原始","8000","16000","22050","32000","44100","48000"},0);
            Spinner channels=field(form,"声道",new String[]{"原始","单声道","立体声"},0);
            dialog.setPositiveButton("选择视频",(d,w)->{
                val(local,"format",fmt.getSelectedItem());val(local,"bitrate",rate.getSelectedItem());
                if(sample.getSelectedItemPosition()!=0)val(local,"sampleRate",sample.getSelectedItem());
                if(channels.getSelectedItemPosition()!=0)val(local,"channels",""+channels.getSelectedItemPosition());
                pick("video/*",40);
            });
        }else{
            String[] hints={"标题","作者","备注"};
            EditText[] fields=new EditText[3];
            for(int n=0;n<3;n++){
                EditText e=new EditText(this);e.setHint(hints[n]);e.setMaxLines(2);e.setTextSize(15);
                e.setFilters(new InputFilter[]{new InputFilter.LengthFilter(160)});fields[n]=e;row(form,e,10);
            }
            dialog.setPositiveButton("选择视频",(d,w)->{
                for(int k=0;k<3;k++)if(fields[k].length()>0)val(local,new String[]{"title","artist","comment"}[k],fields[k].getText().toString());
                pick("video/*",40);
            });
        }
        dialog.show();
    }
    private void pick(String type,int code){
        Intent picker=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType(type).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        if(code==40&&local!=null&&local.optBoolean("pair"))startInDownloads(picker);
        try{startActivityForResult(picker,code);}
        catch(Exception e){toast("未找到文件选择器");}
    }
    @Override protected void onActivityResult(int code,int resultCode,Intent i){
        super.onActivityResult(code,resultCode,i);
        if(code==45){
            String report=pendingReport;pendingReport=null;
            if(resultCode!=RESULT_OK||i==null||i.getData()==null)return;
            if(report==null){toast("报告已过期，请重新导出");return;}
            Uri destination=i.getData();
            network.execute(()->{
                try(java.io.OutputStream out=getContentResolver().openOutputStream(destination,"wt")){
                    out.write(report.getBytes(java.nio.charset.StandardCharsets.UTF_8));
                }catch(Exception ex){handler.post(()->toast("保存失败，请检查存储空间或更换目录"));return;}
                handler.post(()->toast("报告已保存"));
            });
            return;
        }
        if(resultCode!=RESULT_OK||i==null||i.getData()==null){
            if(code==PICK_OFFLINE)offline();
            if((code==40||code==41)&&local!=null&&local.optBoolean("pair")){local=null;offline();}
            return;
        }
        if(code==PICK_DOWNLOAD_FOLDER){setFolder(i.getData(),i.getFlags());return;}
        if(code==51||code==52){themeFile(code,i.getData());return;}
        if(code==PICK_OFFLINE){
            Uri tree=i.getData();
            if(OfflineLibrary.isAndroidRoot(tree)){
                offline("选到了系统目录。请返回内部存储，改选 Download 里存放已导出文件的子文件夹。");
            }else scanOffline(tree);
            return;
        }
        if(local==null)return;
        if(local.optBoolean("pair")&&code==41&&i.getData().toString().equals(local.optString("uri"))){
            toast("两个文件相同，请另选 audio.m4s");pick("*/*",41);return;
        }
        val(local,code==40?"uri":"other",i.getData().toString());
        String action=local.optString("action");
        if(code==40 && (action.equals("mux")||action.equals("embed"))){
            if(local.optBoolean("pair")){toast("再选择 audio.m4s");pick("*/*",41);return;}
            toast(action.equals("mux")?"请选择音频":"请选择 SRT 字幕文件");
            pick(action.equals("mux")?"audio/*":"*/*",41);return;
        }
        enqueue(new JSONArray().put(local));local=null;
    }

    private static final int PICK_DOWNLOAD_FOLDER=53;
    private int accent(){return WHITE==Color.WHITE?BLUE:0xffaac8ff;}
    private Dialog bottomPanel(LinearLayout root,int height,int maxWidth){
        Dialog dialog=new Dialog(this);
        dialog.requestWindowFeature(Window.FEATURE_NO_TITLE);
        dialog.setContentView(root);
        dialog.setCanceledOnTouchOutside(true);
        Window window=dialog.getWindow();
        window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        window.setGravity(Gravity.BOTTOM);
        window.setDimAmount(.38f);
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE|
                WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_HIDDEN);
        window.setLayout(Math.min(getResources().getDisplayMetrics().widthPixels,dp(maxWidth)),height);
        dialog.show();
        return dialog;
    }
    private void folderIcon(LinearLayout host){
        ImageView icon=new ImageView(this);
        icon.setImageDrawable(glyph(R.drawable.ic_directory,accent(),28));
        icon.setBackground(shape(LIGHT,5));icon.setPadding(dp(7),dp(7),dp(7),dp(7));
        put(host,icon,42,42,0,0);gap(host,12);
    }
    private void locationCard(LinearLayout host,int margin){
        LinearLayout line=box(true);
        line.setPadding(dp(15),dp(13),dp(14),dp(13));
        line.setBackground(tap(WHITE,5));row(host,line,margin);
        folderIcon(line);
        String path=SaveFolder.label(prefs);
        LinearLayout bio=box(false);
        row(bio,text("保存位置",15,INK,true),0);
        TextView label=text(path.replace(" / ","  ›  "),13,MUTED,false);
        label.setSingleLine();label.setEllipsize(TextUtils.TruncateAt.MIDDLE);
        row(bio,label,4);put(line,bio,0,WRAP,0,1);gap(line,9);
        TextView change=text("更改",14,accent(),true);
        change.setCompoundDrawables(null,null,glyph(R.drawable.ic_right,accent(),16),null);
        change.setCompoundDrawablePadding(dp(2));put(line,change,WRAP,WRAP,0,0);
        line.setOnClickListener(v->chooseFolder());
        line.setContentDescription("保存位置，"+path+"，点按更改，长按复制");
        line.setOnLongClickListener(v->{copyText("保存位置",path);return true;});
    }
    private void chooseFolder(){
        LinearLayout root=box(false);root.setBackground(shape(WHITE,5));
        ScrollView scrollBox=new ScrollView(this);row(root,scrollBox,0);
        LinearLayout body=box(false);scrollBox.addView(body);
        body.setPadding(dp(20),dp(12),dp(20),dp(20));
        LinearLayout bar=box(true);
        put(bar,text("下载保存位置",19,INK,true),0,WRAP,0,1);
        TextView close=action("取消",0,MUTED,0,null);
        close.setPadding(dp(10),0,0,0);put(bar,close,WRAP,46,0,0);row(body,bar,0);
        LinearLayout folder=box(true);
        folder.setBackground(shape(FIELD,5));folder.setPadding(dp(13),dp(14),dp(13),dp(14));
        folderIcon(folder);
        String path=SaveFolder.label(prefs);
        LinearLayout bio=box(false);
        row(bio,text(SaveFolder.custom(prefs)?"自定义文件夹":"默认文件夹",13,MUTED,false),0);
        TextView label=text(path,15,INK,true);label.setTextIsSelectable(true);row(bio,label,4);
        put(folder,bio,0,WRAP,0,1);row(body,folder,10);
        row(body,text("这里选择成品的保存目录，已有文件不会移动。",14,MUTED,false),14);
        if(Build.VERSION.SDK_INT>=30)
            row(body,text("建议在 Download 下新建子文件夹。系统不允许选择 Android/data 或 Download 根目录。",13,MUTED,false),7);
        LinearLayout actions=box(true);row(body,actions,18);
        TextView select=action("选择文件夹",0,Color.WHITE,BLUE,null);
        boolean custom=SaveFolder.custom(prefs);
        TextView secondary=action(custom?"恢复默认":"复制路径",0,accent(),LIGHT,null);
        put(actions,secondary,0,48,0,1);gap(actions,10);put(actions,select,0,48,0,1.5f);
        Dialog dialog=bottomPanel(root,WRAP,560);
        close.setOnClickListener(v->dialog.dismiss());
        secondary.setOnClickListener(v->{
            if(custom){dialog.dismiss();setFolder(null,0);}else copyText("保存位置",path);
        });
        select.setOnClickListener(v->{
            dialog.dismiss();
            try{startActivityForResult(SaveFolder.picker(prefs),PICK_DOWNLOAD_FOLDER);}
            catch(ActivityNotFoundException e){toast("系统文件选择器不可用");}
        });
    }
    private void setFolder(Uri tree,int flags){
        network.execute(()->{
            try{
                SaveFolder.select(this,tree,flags);
                handler.post(()->{
                    if(isDestroyed())return;
                    toast("保存位置已更新");
                    if(downloads)showTasks();
                    else if(screen==3){
                        int y=scroll.getScrollY();page(3);scroll.post(()->{if(screen==3)scroll.scrollTo(0,y);});
                    }
                });
            }catch(Exception ex){
                handler.post(()->toast("无法使用这个目录，请选择允许读写的子文件夹。原设置已保留。"));
            }
        });
    }

    private void account(){
        LinearLayout profile=card();row(extras,profile,0);
        LinearLayout identity=box(true);
        ImageView avatar=new ImageView(this);avatar.setBackground(shape(LIGHT,5));
        avatar.setImageResource(R.drawable.logo);avatar.setPadding(dp(5),dp(5),dp(5),dp(5));
        put(identity,avatar,52,52,0,0);gap(identity,13);
        LinearLayout bio=box(false);
        TextView title=text("哔哩哔哩账号",18,INK,true);row(bio,title,0);
        TextView summary=text("正在检查登录状态…",13,MUTED,false);row(bio,summary,4);
        put(identity,bio,0,WRAP,0,1);row(profile,identity,0);
        LinearLayout methods=box(true);
        int[] icons={R.drawable.ic_qr,R.drawable.ic_phone,R.drawable.ic_lock};
        for(int i=0;i<3;i++){
            int k=i;
            if(i>0)gap(methods,8);
            TextView method=action(new String[]{"扫码登录","短信登录","密码登录"}[i],0,i==0?Color.WHITE:BLUE,i==0?BLUE:LIGHT,
                v->startActivity(k==0?new Intent(this,QrLoginActivity.class):LoginActivity.intent(this,k==2)));
            method.setCompoundDrawables(null,glyph(icons[i],method.getCurrentTextColor(),21),null,null);
            method.setCompoundDrawablePadding(dp(4));method.setPadding(0,dp(8),0,dp(8));method.setTextSize(13);
            put(methods,method,0,64,0,1);
        }
        methods.setVisibility(View.GONE);row(profile,methods,17);
        TextView logout=action("退出当前账号",0,MUTED,FIELD,v->new AlertDialog.Builder(this).setTitle("退出当前账号？")
                .setMessage("清除本应用的登录状态，保留下载记录。").setNegativeButton("取消",null)
                .setPositiveButton("退出",(d,i)->{
                    android.webkit.WebStorage.getInstance().deleteAllData();
                    android.webkit.CookieManager.getInstance().removeAllCookies(ok->{
                        android.webkit.CookieManager.getInstance().flush();page(3);
                    });
                }).show());
        put(profile,logout,FULL,42,10,0);logout.setVisibility(View.GONE);
        TextView retry=action("重新检查登录状态",0,BLUE,LIGHT,v->page(3));
        retry.setVisibility(View.GONE);put(profile,retry,FULL,44,10,0);
        network.execute(()->{
            try{
                String cookies=android.webkit.CookieManager.getInstance().getCookie("https://api.bilibili.com/");
                if(cookies==null||!cookies.matches("(?s)(?:.*;\\s*)?SESSDATA=[^;\\s]+.*"))
                    throw new BiliApi.NotLoggedIn();
                JSONObject u=Catalog.user();
                handler.post(()->{
                    if(profile.getParent()!=extras)return;
                    title.setText(u.optString("uname","哔哩哔哩账号"));
                    summary.setText("UID "+u.optLong("mid")+"   ·   "+(u.optInt("vipStatus")==1?"大会员":"已登录"));
                    if(!u.optString("face").isEmpty()){avatar.setPadding(0,0,0,0);previews.bind(avatar,u.optString("face"),false);}
                    logout.setVisibility(View.VISIBLE);
                });
            }catch(Exception e){handler.post(()->{
                if(profile.getParent()!=extras)return;
                boolean guest=e instanceof BiliApi.NotLoggedIn;
                summary.setText(guest?"登录后查看收藏夹和可用画质":"暂时无法确认登录状态，已保留本机登录信息");
                methods.setVisibility(guest?View.VISIBLE:View.GONE);
                retry.setVisibility(guest?View.GONE:View.VISIBLE);
                logout.setVisibility(guest?View.GONE:View.VISIBLE);
            });}
        });
        LinearLayout support=card();row(extras,support,14);
        LinearLayout top=box(true);put(top,text("关于与支持",17,INK,true),0,WRAP,0,1);
        put(top,text("v"+Diagnostics.version(this),13,MUTED,false),WRAP,WRAP,0,0);row(support,top,0);
        LinearLayout shortcuts=box(true);
        int[] symbols={R.drawable.ic_person,R.drawable.ic_chart,R.drawable.ic_subtitle};
        for(int k=0;k<INFO_TABS.length;k++){
            int pos=k;
            if(k>0)gap(shortcuts,7);
            TextView entry=action(INFO_TABS[k],0,INK,FIELD,v->showInfo(pos));
            entry.setCompoundDrawables(null,glyph(symbols[k],WHITE==Color.WHITE?BLUE:0xffa7c6ff,23),null,null);
            entry.setCompoundDrawablePadding(dp(6));entry.setTextSize(13);
            entry.setPadding(dp(2),dp(12),dp(2),dp(12));put(shortcuts,entry,0,WRAP,0,1);
        }
        row(support,shortcuts,12);
        locationCard(extras,14);
        LinearLayout settings=card();row(extras,settings,14);
        row(settings,text("下载与外观",17,INK,true),0);
        String[] themes=palettes();
        put(settings,option("主题    "+themes[prefs.getInt("theme",0)],v->choose("主题配色",themes,i->{
            prefs.edit().putInt("theme",i).apply();recreate();
        })),FULL,46,12,0);
        LinearLayout packs=box(true);
        put(packs,action("导入主题",0,BLUE,LIGHT,v->pick("*/*",51)),0,42,0,1);gap(packs,8);
        put(packs,action("导出主题",0,BLUE,LIGHT,v->startActivityForResult(new Intent(Intent.ACTION_CREATE_DOCUMENT)
                .setType("application/zip").putExtra(Intent.EXTRA_TITLE,"BiliDown-theme.zip"),52)),0,42,0,1);
        row(settings,packs,8);
        Switch side=new Switch(this);side.setText("宽屏使用侧栏");side.setTextColor(INK);
        side.setChecked(prefs.getBoolean("rail",false));
        side.setOnCheckedChangeListener((v,b)->{prefs.edit().putBoolean("rail",b).apply();if(getResources().getConfiguration().screenWidthDp>=520)recreate();});
        put(settings,side,FULL,44,4,0);
        int[] qns={16,32,64,80,112,116,120,125,126,127};String[] labels=new String[qns.length];
        for(int i=0;i<labels.length;i++)labels[i]=BiliApi.quality(qns[i]);
        put(settings,option("默认画质    "+BiliApi.quality(prefs.getInt("qn",64)),v->choose("优先画质",labels,i->{
            prefs.edit().putInt("qn",qns[i]).apply();page(3);
        })),FULL,46,8,0);
        String[] codecs={"avc","hev","av01"},names={"H.264","H.265","AV1"};
        int picked=Math.max(0,Arrays.asList(codecs).indexOf(prefs.getString("codec","avc")));
        put(settings,option("合并时优先编码    "+names[picked],v->choose("优先编码",names,i->{
            prefs.edit().putString("codec",codecs[i]).apply();page(3);
        })),FULL,46,8,0);
        int threads=prefs.getInt("threads",1);
        put(settings,option("下载线程    "+threads,v->choose("单文件下载线程",new String[]{"1 · 单线程","2 · 双线程","4 · 四线程","8 · 八线程"},i->{
            prefs.edit().putInt("threads",1<<i).apply();page(3);
        })),FULL,46,8,0);
        Switch folders=new Switch(this);folders.setTextColor(INK);folders.setText("按 UP 主创建文件夹");
        folders.setChecked(prefs.getBoolean("byUploader",false));
        folders.setOnCheckedChangeListener((v,on)->prefs.edit().putBoolean("byUploader",on).apply());
        put(settings,folders,FULL,46,8,0);
        toggle(settings,"按合集或分 P 归档","seriesFolder",false);
        toggle(settings,"队列完成后通知","notifyDone",true);
        put(settings,option("网络代理    "+(BiliApi.proxy.isEmpty()?"跟随系统":"已配置"),v->proxySetting()),FULL,46,8,0);
    }

    private void openOfficial(String link){
        Intent i=new Intent(Intent.ACTION_VIEW,Uri.parse(link)).setPackage("tv.danmaku.bili");
        try{startActivity(i);}catch(ActivityNotFoundException e){toast("未安装哔哩哔哩客户端，或客户端不支持此链接");}
    }
    private String canonical(){
        if(data.has("kind")){
            return "https://www.bilibili.com/"+(data.optString("kind").equals("pgc")?"bangumi":"cheese")+
                "/play/ep"+pages().optJSONObject(part).optLong("ep");
        }
        return BiliApi.SITE+"video/"+data.optString("bvid")+"/?p="+(part+1);
    }
    private static final int PICK_OFFLINE=50;
    private static final String BILI_CACHE="Android/data/tv.danmaku.bili/download";
    private void startInDownloads(Intent intent){
        intent.putExtra(android.provider.DocumentsContract.EXTRA_INITIAL_URI,
                android.provider.DocumentsContract.buildDocumentUri("com.android.externalstorage.documents","primary:Download"));
    }
    private void pickExportedCache(){
        Intent intent=new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        startInDownloads(intent);
        try{startActivityForResult(intent,PICK_OFFLINE);}
        catch(ActivityNotFoundException e){toast("当前系统缺少文件选择器");}
    }
    private void offline(){offline(null);}
    private void offline(String reason){
        boolean restricted=Build.VERSION.SDK_INT>=30;
        LinearLayout panel=box(false);panel.setBackground(shape(WHITE,5));
        LinearLayout bar=box(true);bar.setPadding(dp(18),dp(8),dp(6),0);
        put(bar,text("缓存导入",20,INK,true),0,WRAP,0,1);
        TextView close=action("关闭",0,MUTED,0,null);
        put(bar,close,WRAP,48,0,0);row(panel,bar,0);
        ScrollView wrap=new ScrollView(this);
        put(panel,wrap,FULL,WRAP,0,1);
        LinearLayout guide=box(false);guide.setPadding(dp(18),dp(6),dp(18),dp(20));wrap.addView(guide);
        if(reason!=null)row(guide,text(reason,14,WHITE==Color.WHITE?0xffb43527:0xffff9d8a,true),0);
        LinearLayout note=box(false);
        note.setBackground(shape(LIGHT,5));note.setPadding(dp(13),dp(12),dp(13),dp(12));
        row(guide,note,reason==null?0:10);
        boolean connected=CacheAccess.granted();
        row(note,text("直接浏览 B 站缓存",16,INK,true),0);
        row(note,text(connected?"Shizuku 已授权 · 仅读取标准版默认缓存目录":
                "系统选择器只显示 media 时，可选用 Shizuku 读取标准版的离线视频。部分设备仍可能限制访问。",14,MUTED,false),6);
        TextView direct=action(connected?"浏览离线视频":"连接 Shizuku",0,Color.WHITE,BLUE,null);
        put(note,direct,FULL,46,12,0);
        row(guide,text("已有导出的缓存文件",16,INK,true),19);
        row(guide,text("例如文件放在 Download/B站缓存，进入「B站缓存」后点「使用此文件夹」。支持完整缓存目录，或同一目录中的 video.m4s 和 audio.m4s。",14,MUTED,false),6);
        TextView folder=option("选择已导出的文件夹",null);
        TextView pair=option("分别选择视频和音频",null);
        put(guide,folder,FULL,48,11,0);put(guide,pair,FULL,48,7,0);
        row(guide,text("合并后保存到  "+SaveFolder.label(prefs),13,MUTED,false),9);
        row(guide,text("无法访问缓存？",16,INK,true),16);
        row(guide,text("可以粘贴原视频分享链接重新下载，需要联网。",14,MUTED,false),5);
        TextView link=option("用视频链接解析",null);put(guide,link,FULL,46,8,0);
        TextView help=action("查看原缓存路径和转存说明",0,accent(),0,null);
        put(guide,help,FULL,46,7,0);
        Dialog dialog=bottomPanel(panel,WRAP,580);
        close.setOnClickListener(v->dialog.dismiss());
        direct.setOnClickListener(v->{dialog.dismiss();requestCache();});
        link.setOnClickListener(v->{
            dialog.dismiss();
            prompt("解析原视频","粘贴分享链接或输入 BV 号",false,this::jump);
        });
        folder.setOnClickListener(v->{dialog.dismiss();pickExportedCache();});
        pair.setOnClickListener(v->{
            dialog.dismiss();
            local=val(item("local","缓存合并_"+System.currentTimeMillis()),"action","mux");
            val(local,"pair",true);toast("先选择 video.m4s");pick("*/*",40);
        });
        help.setOnClickListener(v->cacheHelp(restricted));
    }
    private void cacheHelp(boolean restricted){
        ScrollView wrap=new ScrollView(this);
        LinearLayout guide=box(false);guide.setBackgroundColor(WHITE);
        guide.setPadding(dp(20),dp(12),dp(20),dp(16));wrap.addView(guide);
        row(guide,text("B 站标准版常见路径",16,INK,true),0);
        TextView path=text("内部存储 / "+BILI_CACHE,14,accent(),true);
        path.setTextIsSelectable(true);row(guide,path,6);
        row(guide,text(restricted?"系统选择器无法打开 Android/data。可尝试授权 Shizuku 只读访问，或选择已导出的文件。":"如改过缓存位置，请以客户端设置为准。",13,MUTED,false),7);
        row(guide,text("如何保留已有缓存",16,INK,true),16);
        row(guide,text("如果已通过设备支持的方式导出文件，请把整个视频文件夹放到手机的 Download/B站缓存 下，保留文件名和层级。",14,INK,false),6);
        LinearLayout sample=box(false);
        sample.setPadding(dp(12),dp(10),dp(12),dp(10));sample.setBackground(shape(FIELD,5));
        row(sample,text("Download / B站缓存   ← 选这层",14,accent(),true),0);
        row(sample,text("    └─ 视频编号 / 分集目录",13,INK,false),6);
        row(sample,text("         ├─ entry.json",13,INK,false),3);
        row(sample,text("         └─ 画质目录",13,INK,false),3);
        row(sample,text("              video.m4s + audio.m4s",13,MUTED,false),4);
        row(guide,sample,10);
        row(guide,text("若没有可访问的文件，且原视频无法再次下载，请保留 B 站内的离线缓存，避免清除数据或卸载客户端。",14,MUTED,false),13);
        new AlertDialog.Builder(this).setTitle("原缓存路径与转存").setView(wrap)
            .setNegativeButton("返回",null)
            .setPositiveButton("复制路径",(d,w)->copyText("缓存路径",BILI_CACHE)).show();
    }
    private static final int SHIZUKU_CACHE=711;
    private static final String SHIZUKU_APP="moe.shizuku.privileged.api";
    private boolean awaitingCachePermission;
    private final rikka.shizuku.Shizuku.OnRequestPermissionResultListener permissionResult=(code,result)->{
        if(code!=SHIZUKU_CACHE||!awaitingCachePermission)return;
        awaitingCachePermission=false;
        if(isFinishing()||isDestroyed())return;
        if(result==0)scanBiliCache();
        else offline("未获得 Shizuku 授权。可在 Shizuku 的应用管理中允许本应用，或选择已导出的文件。");
    };
    private boolean shizukuInstalled(){
        try{getPackageManager().getPackageInfo(SHIZUKU_APP,0);return true;}
        catch(android.content.pm.PackageManager.NameNotFoundException e){return false;}
    }
    private void shizukuSetup(){
        boolean installed=shizukuInstalled();
        new AlertDialog.Builder(this).setTitle(installed?"Shizuku 尚未连接":"尚未安装 Shizuku")
                .setMessage((installed?"请在 Shizuku 中确认服务正在运行，再返回本应用重试。":
                        "直接浏览需要单独安装并启动 Shizuku 13 或更高版本。")+
                        "\n\n无需安装也能导入已导出的文件。授权后仍受设备和系统版本限制。")
                .setPositiveButton(installed?"打开 Shizuku":"查看官方指南",(d,w)->{
                    Intent i=installed?getPackageManager().getLaunchIntentForPackage(SHIZUKU_APP):
                            new Intent(Intent.ACTION_VIEW,Uri.parse("https://shizuku.rikka.app/zh-hans/guide/setup/"));
                    try{if(i!=null)startActivity(i);else toast("请手动打开 Shizuku");}
                    catch(ActivityNotFoundException e){toast("未找到可打开的应用");}
                }).setNegativeButton("返回",(d,w)->offline()).show();
    }
    private void requestCache(){
        try{
            if(!rikka.shizuku.Shizuku.pingBinder()){shizukuSetup();return;}
            if(rikka.shizuku.Shizuku.getVersion()<13){offline("请将 Shizuku 更新至 13 或以上版本。");return;}
            if(CacheAccess.granted()){scanBiliCache();return;}
            if(rikka.shizuku.Shizuku.shouldShowRequestPermissionRationale()){
                offline("之前未允许访问。请在 Shizuku 的应用管理中授权，或选择下方的普通导入。");return;
            }
            new AlertDialog.Builder(this).setTitle("允许读取离线视频？")
                .setMessage("Shizuku 授予应用的权限比单个文件夹更广。本功能只读内部存储下的 B 站标准版缓存。\n\n"+BILI_CACHE+
                    "\n\n可在 Shizuku 中撤销。未授权仍可使用普通文件导入。")
                .setNegativeButton("取消",(d,w)->offline())
                .setPositiveButton("请求授权",(d,w)->{
                    awaitingCachePermission=true;
                    try{rikka.shizuku.Shizuku.requestPermission(SHIZUKU_CACHE);}
                    catch(RuntimeException ex){awaitingCachePermission=false;shizukuSetup();}
                }).show();
        }catch(RuntimeException ex){shizukuSetup();}
    }
    private void scanBiliCache(){
        fetch("读取 B 站离线缓存",()->{
            try(CacheAccess access=new CacheAccess(this)){
                return new OfflineLibrary(access.reader).scanBili();
            }
        },lib->showLibrary(lib,true));
    }
    private void scanOffline(Uri uri){
        fetch("扫描本地缓存",()->new OfflineLibrary(getContentResolver(),uri).scan(),lib->showLibrary(lib,false));
    }
    private void showLibrary(OfflineLibrary lib,boolean direct){
        if(lib.entries.isEmpty()){
            offline(lib.skipped>0?"跳过 "+lib.skipped+" 条不完整、不可读或不支持的缓存。":
                    lib.mediaOnly?"未找到完整的音视频对。请确认同一目录有 video.m4s 和 audio.m4s。":
                    direct?"标准目录中未找到完整的离线视频，请检查 B 站的缓存位置。":"未找到缓存。请选择包含 entry.json 或成对 .m4s 文件的目录。");
            return;
        }
        int n=lib.entries.size();
        boolean[] picked=new boolean[n];
        if(!direct||n==1)Arrays.fill(picked,true);
        LinearLayout panel=box(false);
        panel.setBackground(shape(WHITE,5));panel.setPadding(dp(16),dp(9),dp(16),dp(14));
        LinearLayout bar=box(true);
        put(bar,text(direct?"B 站离线缓存":"本地缓存",19,INK,true),0,WRAP,0,1);
        TextView close=action("关闭",0,MUTED,0,null);put(bar,close,WRAP,44,0,0);row(panel,bar,0);
        TextView subtitle=text((direct?"Shizuku  ·  只读":"文件夹导入")+"  ·  "+n+" 条"+(lib.skipped>0?"  ·  已跳过 "+lib.skipped+" 条":""),13,MUTED,false);
        row(panel,subtitle,0);
        LinearLayout searchBar=box(true);
        EditText search=new EditText(this);search.setSingleLine();search.setTextSize(14);
        search.setBackground(shape(FIELD,5));search.setHint("搜索标题或分集");search.setHintTextColor(MUTED);
        search.setTextColor(INK);search.setPadding(dp(10),0,dp(10),0);search.setImeOptions(EditorInfo.IME_ACTION_DONE);
        search.setCompoundDrawables(glyph(R.drawable.ic_search,MUTED,18),null,null,null);search.setCompoundDrawablePadding(dp(6));
        put(searchBar,search,0,44,0,1);
        TextView all=action("全选",0,accent(),0,null);put(searchBar,all,WRAP,44,0,0);row(panel,searchBar,14);
        ListView list=imageList();list.setChoiceMode(ListView.CHOICE_MODE_MULTIPLE);
        put(panel,list,FULL,0,9,1);
        TextView empty=text("没有匹配的缓存",14,MUTED,false);empty.setGravity(Gravity.CENTER);
        put(panel,empty,FULL,0,9,1);list.setEmptyView(empty);
        row(panel,text("保存到  "+SaveFolder.label(prefs),13,MUTED,false),10);
        TextView add=action("导入所选",0,Color.WHITE,BLUE,null);put(panel,add,FULL,48,12,0);
        int h=getResources().getConfiguration().screenHeightDp;
        Dialog dialog=bottomPanel(panel,dp(Math.min(Math.max(280,h-36),260+Math.min(n,9)*86)),640);
        panel.setFocusableInTouchMode(true);panel.requestFocus();
        close.setOnClickListener(v->dialog.dismiss());
        ArrayList<Integer> visible=new ArrayList<>();
        BaseAdapter adapter=new BaseAdapter(){
            public int getCount(){return visible.size();}
            public long getItemId(int p){return visible.get(p);}
            public OfflineLibrary.Entry getItem(int p){return lib.entries.get(visible.get(p));}
            public View getView(int p,View old,ViewGroup parent){
                CheckedTextView t=old==null?new CheckedTextView(MainActivity.this):(CheckedTextView)old;
                OfflineLibrary.Entry entry=getItem(p);
                if(old==null){
                    android.util.TypedValue icon=new android.util.TypedValue();
                    if(getTheme().resolveAttribute(android.R.attr.listChoiceIndicatorMultiple,icon,true))
                        t.setCheckMarkDrawable(icon.resourceId);
                }
                t.setCheckMarkTintList(ColorStateList.valueOf(accent()));t.setTextColor(INK);
                t.setTextSize(15);t.setGravity(Gravity.CENTER_VERTICAL);t.setMinHeight(dp(75));
                t.setPadding(dp(4),dp(10),dp(8),dp(10));
                SpannableString label=new SpannableString(entry.title+"\n"+entry.description);
                int start=entry.title.length()+1;
                label.setSpan(new android.text.style.ForegroundColorSpan(MUTED),start,label.length(),0);
                label.setSpan(new android.text.style.RelativeSizeSpan(.85f),start,label.length(),0);
                t.setText(label);t.setChecked(picked[visible.get(p)]);
                t.setBackground(shape(t.isChecked()?LIGHT:WHITE,4));
                return t;
            }
        };
        list.setAdapter(adapter);
        Runnable update=()->{
            int count=countParts(picked);
            boolean full=!visible.isEmpty();
            for(int pos:visible)if(!picked[pos]){full=false;break;}
            all.setText(full?"取消全选":visible.size()==n?"全选":"全选结果");
            all.setEnabled(!visible.isEmpty());add.setEnabled(count>0);add.setAlpha(count>0?1:.5f);
            add.setText("导入所选 ("+count+")");list.invalidateViews();
        };
        Runnable reload=()->{
            String key=search.getText().toString().trim().toLowerCase(Locale.ROOT);
            list.clearChoices();visible.clear();
            for(int i=0;i<n;i++)if(lib.entries.get(i).title.toLowerCase(Locale.ROOT).contains(key))visible.add(i);
            adapter.notifyDataSetChanged();
            for(int i=0;i<visible.size();i++)if(picked[visible.get(i)])list.setItemChecked(i,true);
            list.setSelection(0);update.run();
        };
        search.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int a,int b,int c){}
            public void onTextChanged(CharSequence s,int a,int b,int c){reload.run();}
            public void afterTextChanged(Editable s){}
        });
        list.setOnItemClickListener((parent,v,p,id)->{picked[visible.get(p)]=list.isItemChecked(p);update.run();});
        all.setOnClickListener(v->{
            boolean on=list.getCheckedItemCount()!=visible.size();
            for(int i=0;i<visible.size();i++){picked[visible.get(i)]=on;list.setItemChecked(i,on);}
            update.run();
        });
        add.setOnClickListener(v->{
            boolean comments=false;
            for(int i=0;i<n;i++)if(picked[i]&&lib.entries.get(i).comments!=null)comments=true;
            Pick save=type->{
                JSONArray jobs=new JSONArray();
                for(int i=0;i<n;i++)if(picked[i]){
                    OfflineLibrary.Entry entry=lib.entries.get(i);
                    if(type!=2)jobs.put(entry.media);
                    if(type!=0&&entry.comments!=null)jobs.put(entry.comments);
                }
                dialog.dismiss();enqueue(jobs);
            };
            if(comments)choose("导出到下载目录",new String[]{"仅视频","视频与弹幕","仅弹幕"},save);
            else save.take(0);
        });
        reload.run();
    }
    private void inspectFile(JSONObject r){
        Uri uri=Uri.parse(r.optString("uri"));
        String mime=r.optString("mime","video/mp4");
        String size=String.format(Locale.ROOT,"%.2f MB",r.optLong("size")/1048576d);
        String label=r.optString("title");
        String info=r.optString("folder",DownloadService.FOLDER)+"\n"+size+"    ·    "+mime;
        if(r.has("duration"))info+="\n耗时 "+String.format(Locale.ROOT,"%.1f 秒",r.optLong("duration")/1000d);
        if(!r.optString("bv").isEmpty())info+="\n"+r.optString("bv");
        JSONObject retry=r.optJSONObject("retry");
        if(retry!=null&&!retry.optString("author").isEmpty())info+="\nUP 主  "+retry.optString("author");
        String[] actions=retry==null?new String[]{"打开文件","分享文件"}:new String[]{"打开文件","分享文件","重新下载"};
        choose(label+"\n"+info,actions,k->{
            if(k==2){enqueue(new JSONArray().put(retry));return;}
            try(android.os.ParcelFileDescriptor fd=getContentResolver().openFileDescriptor(uri,"r")){
                Intent i=k==0?new Intent(Intent.ACTION_VIEW).setDataAndType(uri,mime):
                    new Intent(Intent.ACTION_SEND).setType(mime).putExtra(Intent.EXTRA_STREAM,uri);
                i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                startActivity(k==0?i:Intent.createChooser(i,"分享文件"));
            }catch(ActivityNotFoundException e){toast("未找到支持此文件的应用");}
            catch(Exception e){toast("文件已被移走或删除");}
        });
    }
    private void records(LinearLayout host,JSONArray records){
        LinearLayout list=box(false);
        if(records.length()>0){
            EditText search=new EditText(this);
            search.setTextColor(INK);search.setHint("搜索文件名、BV 号或文件夹");search.setHintTextColor(MUTED);
            search.setSingleLine();search.setBackground(shape(WHITE,5));search.setTextSize(14);
            search.setPadding(dp(12),0,dp(12),0);put(host,search,FULL,44,8,0);
            search.addTextChangedListener(new TextWatcher(){
                public void beforeTextChanged(CharSequence s,int start,int count,int after){}
                public void onTextChanged(CharSequence s,int start,int before,int count){
                    String key=s.toString().trim().toLowerCase(Locale.ROOT);
                    for(int i=0;i<list.getChildCount();i++){
                        View row=list.getChildAt(i);
                        row.setVisibility(row.getTag().toString().contains(key)?View.VISIBLE:View.GONE);
                    }
                }
                public void afterTextChanged(Editable e){}
            });
        }
        row(host,list,0);
        for(int j=0;j<records.length();j++){
            JSONObject r=records.optJSONObject(j);
            if(r==null)continue;
            String when=new SimpleDateFormat("MM-dd HH:mm",Locale.ROOT).format(new Date(r.optLong("date")));
            item(list,r.optString("title"),r.optString("folder",DownloadService.FOLDER)+"  ·  "+when,true,j>=8||r.optJSONObject("retry")==null?"":r.optJSONObject("retry").optString("pic"),v->inspectFile(r));
            list.getChildAt(list.getChildCount()-1).setTag((r.optString("title")+r.optString("bv")+r.optString("folder")).toLowerCase(Locale.ROOT));
        }
    }
    private void restore(){
        JSONArray q=DownloadService.restorable(this);
        if(q.length()==0||DownloadService.active!=null)return;
        new AlertDialog.Builder(this).setTitle("上次有 "+q.length()+" 个任务未完成")
            .setMessage("恢复后会重新获取下载地址并重新开始未完成的任务。")
            .setNegativeButton("稍后",null).setNeutralButton("放弃任务",(d,i)->{
                prefs.edit().remove(DownloadService.RECOVER).apply();showTasks();
            }).setPositiveButton("恢复任务",(d,i)->dispatch(q)).show();
    }
    private void extra(String type){
        if(data==null){
            prompt("视频链接","请输入视频链接或 BV 号",false,s->{nextTool=type;jump(s);});
            return;
        }
        if(type.equals("cover")){
            ImageView cover=new ImageView(this);
            cover.setAdjustViewBounds(true);cover.setMinimumHeight(dp(160));cover.setMaxHeight(getResources().getDisplayMetrics().heightPixels*2/3);
            String source=data.optString("pic");
            new AlertDialog.Builder(this).setTitle("封面原图").setView(cover)
                .setPositiveButton("保存原图",(d,w)->enqueue(new JSONArray().put(job(part,qn(),"cover"))))
                .setNeutralButton("复制链接",(d,w)->getSystemService(android.content.ClipboardManager.class)
                    .setPrimaryClip(ClipData.newPlainText("封面",source))).setNegativeButton("关闭",null).show();
            previews.bind(cover,source,true);
        }else if(type.equals("comments")){
            JSONObject base=job(part,qn(),"xml");
            fetch("弹幕解析",()->Captions.parse(Captions.comments(base.getLong("cid"))),rows->{
                if(rows.length()==0){toast("未获取到弹幕");return;}
                String[] labels=new String[rows.length()];
                for(int i=0;i<rows.length();i++){
                    JSONObject line=rows.getJSONObject(i);
                    labels[i]=duration((long)line.optDouble("from"))+"   "+line.optString("content");
                }
                boolean[] selected=new boolean[labels.length];Arrays.fill(selected,true);
                selectMany("选择弹幕 · "+labels.length+" 条",labels,selected,b->{
                    JSONArray subset=new JSONArray();
                    for(int i=0;i<b.length;i++)if(b[i])subset.put(rows.opt(i));
                    choose("弹幕格式",new String[]{"XML","ASS","SRT","JSON"},n->{
                        String fmt=new String[]{"xml","ass","srt","json"}[n];
                        String title=base.optString("title")+" - 弹幕";
                        fetch("准备导出",()->{
                            java.io.File file=java.io.File.createTempFile("comment-",".json",getCacheDir());
                            try(java.io.FileOutputStream out=new java.io.FileOutputStream(file)){
                                out.write(subset.toString().getBytes("UTF-8"));
                            }
                            return file.getName();
                        },f->enqueue(new JSONArray().put(val(val(item("selected",title),"format",fmt),"fileName",f))));
                    });
                });
            });
        }else if(type.equals("sub"))captionPicker();
        else multi();
    }
    private void chart(){
        fetch("音乐排行榜",()->Catalog.api("copyright-music-publicity/toplist/all_period?list_type=1").getJSONObject("list"),years->{
            List<JSONObject> periods=new ArrayList<>();
            for(Iterator<String> y=years.keys();y.hasNext();){
                JSONArray rows=years.optJSONArray(y.next());if(rows==null)continue;
                for(int i=0;i<rows.length();i++)if(rows.optJSONObject(i)!=null)periods.add(rows.optJSONObject(i));
            }
            periods.sort((a,b)->Long.compare(b.optLong("publish_time"),a.optLong("publish_time")));
            if(periods.isEmpty()){toast("没有可用榜单");return;}
            String[] titles=new String[periods.size()];
            for(int i=0;i<titles.length;i++)titles[i]=periods.get(i).optString("priod","榜单 "+periods.get(i).optLong("ID"));
            choose("选择榜单",titles,i->fetch("歌曲列表",()->Catalog.api("copyright-music-publicity/toplist/music_list?list_id="+periods.get(i).optLong("ID")).getJSONArray("list"),a->{
                String[] music=new String[a.length()];
                for(int j=0;j<music.length;j++)music[j]=(j+1)+". "+a.getJSONObject(j).optString("music_title")+" · "+a.getJSONObject(j).optString("singer");
                List<String> images=new ArrayList<>();
                for(int k=0;k<a.length();k++)images.add(picture(a.optJSONObject(k)));
                chooseImage(titles[i],music,images,true,n->{
                    String id=a.optJSONObject(n).optString("music_id");
                    if(id.matches("(?i)au[0-9]+"))openSong(id.substring(2));
                    else openOfficial("https://search.bilibili.com/all?keyword="+Uri.encode(a.optJSONObject(n).optString("music_title")));
                });
            }));
        });
    }
    private String nextTool;
    private void toggle(LinearLayout host,String name,String key,boolean init){
        Switch t=new Switch(this);t.setTextColor(INK);t.setText(name);t.setChecked(prefs.getBoolean(key,init));
        t.setOnCheckedChangeListener((v,on)->prefs.edit().putBoolean(key,on).apply());
        put(host,t,FULL,45,4,0);
    }

    private void navigation(){
        Dialog drawer=new Dialog(this);
        drawer.requestWindowFeature(Window.FEATURE_NO_TITLE);
        ScrollView wrap=new ScrollView(this);LinearLayout list=box(false);
        list.setBackgroundColor(WHITE);list.setPadding(dp(16),dp(20),dp(16),dp(12));
        wrap.addView(list);drawer.setContentView(wrap);
        Window w=drawer.getWindow();w.setGravity(Gravity.START);w.setBackgroundDrawable(new ColorDrawable(WHITE));
        w.setLayout(Math.min(dp(316),getResources().getDisplayMetrics().widthPixels*85/100),FULL);
        row(list,text("全部功能",21,INK,true),0);
        String[] labels={"综合下载","视频解析","弹幕解析","收藏夹","封面下载","下载历史","直播","表情包","音频解析","字幕解析","作者信息","系统信息","诊断日志","本地视频工具","设置"};
        Runnable[] go={()->extra("all"),()->page(0),()->extra("comments"),this::folders,()->extra("cover"),()->page(2),
            ()->prompt("直播间","直播间链接或房间号",false,s->openRoom(id(s,"live\\.bilibili\\.com/(?:blanc/)?([0-9]+)"))),
            this::emojis,()->prompt("歌曲","AU 号或歌曲链接",false,s->openSong(id(s,"au([0-9]+)"))),()->extra("sub"),
            ()->showInfo(0),()->showInfo(1),()->showInfo(2),
            this::videoTools,()->page(3)};
        for(int i=0;i<labels.length;i++){
            Runnable click=go[i];
            put(list,option(labels[i],v->{drawer.dismiss();click.run();}),FULL,45,i==0?16:6,0);
        }
        drawer.show();
    }
    private void themeFile(int code,Uri uri){
        network.execute(()->{
            try{
                if(code==51){
                    JSONObject c;
                    try(java.io.InputStream in=getContentResolver().openInputStream(uri)){c=ThemePack.parse(in);}
                    String name=c.getString("name");int brand=c.getInt("brand"),background=c.getInt("bg");
                    handler.post(()->{
                        if(isDestroyed()||isFinishing())return;
                        new AlertDialog.Builder(this).setTitle("应用主题「"+name+"」？")
                                .setMessage("读取主题主色、背景和宽屏侧栏选项，替换上次导入的配色。")
                                .setNegativeButton("取消",null).setPositiveButton("应用",(d,i)->{
                                    prefs.edit().putInt("theme",4).putString("pack",name).putInt("packBrand",brand)
                                        .putInt("packBg",background).putBoolean("rail",c.optBoolean("rail")).apply();recreate();
                                }).show();
                    });
                }else{
                    try(java.io.OutputStream out=getContentResolver().openOutputStream(uri,"wt")){
                        ThemePack.save(out,palettes()[prefs.getInt("theme",0)],BLUE,pageBackground,prefs.getBoolean("rail",false));
                    }
                    handler.post(()->toast("已导出主题包"));
                }
            }catch(Exception e){handler.post(()->toast(code==51?"无法导入，请选择带有主色的 JSON 或 ZIP 主题包":"无法导出主题包"));}
        });
    }
    private void proxySetting(){
        EditText field=new EditText(this);
        field.setSingleLine();field.setHint("http://主机:端口 或 socks5://主机:端口");
        field.setText(BiliApi.proxy);field.setTextSize(14);
        new AlertDialog.Builder(this).setTitle("网络代理").setMessage("用于解析及下载请求。短信和密码登录使用系统网络。仅使用你信任的代理。")
            .setView(field).setNeutralButton("跟随系统",(d,w)->saveProxy("")).setNegativeButton("取消",null)
            .setPositiveButton("保存",(d,w)->{
                String value=field.getText().toString().trim();
                try{BiliApi.proxyFor(value);saveProxy(value);}catch(Exception e){toast("请填写正确的代理类型、主机与端口");}
            }).show();
    }
    private void saveProxy(String s){
        BiliApi.proxy=s;prefs.edit().putString("proxy",s).apply();page(3);
    }
}

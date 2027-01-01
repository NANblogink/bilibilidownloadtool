package cn.bilidown.mobile;

import android.app.Activity;
import android.content.*;
import android.graphics.*;
import android.graphics.drawable.*;
import android.view.*;
import android.widget.*;
import java.util.function.BooleanSupplier;

final class LoginSheet {
    final Activity a;
    final LinearLayout panel,body;
    final int ink,muted,accent,brand,field,paper,pale;
    final TextView[] tabs=new TextView[3];
    private int dp(int n){return Math.round(a.getResources().getDisplayMetrics().density*n);}
    private LinearLayout box(boolean horizontal){
        LinearLayout l=new LinearLayout(a);l.setOrientation(horizontal?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
        l.setGravity(horizontal?Gravity.CENTER_VERTICAL:Gravity.CENTER_HORIZONTAL);return l;
    }
    private TextView label(String s,int size,int color,boolean bold){
        TextView v=new TextView(a);v.setText(s);v.setTextSize(size);v.setTextColor(color);
        if(bold)v.setTypeface(Typeface.DEFAULT_BOLD);return v;
    }
    private void add(LinearLayout l,View v,int w,int h,int top,float weight){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(w>0?dp(w):w,h>0?dp(h):h,weight);
        p.topMargin=dp(top);l.addView(v,p);
    }
    GradientDrawable shape(int color,int radius){
        GradientDrawable g=new GradientDrawable();g.setColor(color);g.setCornerRadius(dp(radius));return g;
    }
    Drawable icon(int id,int size,int color){
        Drawable d=a.getDrawable(id).mutate();d.setTint(color);d.setBounds(0,0,dp(size),dp(size));return d;
    }
    LoginSheet(Activity activity,int active,BooleanSupplier blocked){
        a=activity;SharedPreferences prefs=a.getSharedPreferences("local",0);
        int theme=prefs.getInt("theme",0);
        int base=theme==4?prefs.getInt("packBg",0xfff5f7fc):theme==1?0xff111c2d:0xfff5f7fc;
        boolean dark=Color.luminance(base)<.3;
        brand=theme==4?prefs.getInt("packBrand",0xff2164ec):theme==2?0xffc5366b:theme==3?0xff007e76:0xff2164ec;
        ink=dark?0xffedf2ff:0xff152545;muted=dark?0xffa8b9d6:0xff5b6b83;
        paper=dark?0xff1c283b:Color.WHITE;field=dark?0xff111c2d:0xfff3f6fb;
        accent=dark?0xffa7c6ff:brand;
        pale=Color.rgb((Color.red(brand)+Color.red(paper)*8)/9,(Color.green(brand)+Color.green(paper)*8)/9,
                (Color.blue(brand)+Color.blue(paper)*8)/9);
        Window w=a.getWindow();w.setStatusBarColor(pale);w.setNavigationBarColor(base);
        if(dark)w.getDecorView().setSystemUiVisibility(0);
        ScrollView scroll=new ScrollView(a);scroll.setFillViewport(true);
        scroll.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,new int[]{pale,base,base}));
        FrameLayout frame=new FrameLayout(a);scroll.addView(frame);
        body=box(false);body.setPadding(dp(17),dp(4),dp(17),dp(20));
        frame.addView(body,new FrameLayout.LayoutParams(
                Math.min(dp(480),a.getResources().getDisplayMetrics().widthPixels),-2,Gravity.TOP|Gravity.CENTER_HORIZONTAL));
        TextView back=label("返回",15,ink,false);back.setGravity(Gravity.CENTER_VERTICAL);
        back.setCompoundDrawables(icon(R.drawable.ic_back,21,ink),null,null,null);
        back.setOnClickListener(v->a.finish());add(body,back,-1,46,0,0);
        LinearLayout hero=box(true);
        ImageView logo=new ImageView(a);logo.setImageResource(R.drawable.logo);add(hero,logo,49,49,0,0);
        LinearLayout titles=box(false);titles.setPadding(dp(13),0,0,0);
        add(titles,label("登录哔哩哔哩",23,ink,true),-1,-2,0,0);
        add(titles,label("查看收藏夹，使用账号可用的画质",13,muted,false),-1,-2,3,0);
        add(hero,titles,0,-2,0,1);add(body,hero,-1,-2,9,0);
        panel=box(false);panel.setBackground(shape(paper,5));panel.setElevation(dp(1));
        panel.setOutlineSpotShadowColor(0x44344d93);panel.setPadding(dp(16),dp(4),dp(16),dp(12));
        add(body,panel,-1,-2,21,0);LinearLayout strip=box(true);
        String[] names={"扫码登录","短信登录","密码登录"};
        for(int i=0;i<3;i++){
            int k=i;
            LinearLayout cell=box(false);
            TextView t=tabs[i]=label(names[i],15,i==active?accent:muted,i==active);
            t.setGravity(Gravity.CENTER);t.setSelected(k==active);add(cell,t,-1,49,0,0);
            View line=new View(a);line.setBackground(shape(i==active?accent:Color.TRANSPARENT,1));add(cell,line,34,3,0,0);
            if(i!=active)t.setOnClickListener(v->{
                if(blocked.getAsBoolean())return;
                a.startActivity(k==0?new Intent(a,QrLoginActivity.class):LoginActivity.intent(a,k==2));
                a.finish();
            });
            add(strip,cell,0,-2,0,1);
        }
        add(panel,strip,-1,-2,0,0);
        View separator=new View(a);separator.setBackgroundColor(field);add(panel,separator,-1,1,0,0);
        a.setContentView(scroll);
    }
    void note(String s){
        TextView hint=label(s,13,muted,false);hint.setLineSpacing(dp(4),1);hint.setGravity(Gravity.START);
        hint.setPadding(dp(5),0,dp(5),0);add(body,hint,-1,-2,14,0);
    }
}
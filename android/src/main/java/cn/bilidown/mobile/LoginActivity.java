package cn.bilidown.mobile;

import android.app.*;
import android.content.*;
import android.content.res.Configuration;
import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.*;
import android.text.*;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import com.geetest.sdk.*;
import com.geetest.sdk.utils.GT3Protocol;
import java.util.concurrent.*;

public final class LoginActivity extends Activity {
    private LoginSheet sheet;
    private int BLUE,INK,MUTED;
    private static final String[] REGIONS={"中国大陆 +86","中国香港 +852","中国澳门 +853","中国台湾 +886","美国 / 加拿大 +1","其他区号"};
    private static final String[] DIAL={"86","852","853","886","1"};
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private TextView region,send,login,notice,swap,scan;
    private EditText user,secret;
    private CheckBox consent;
    private String cid="86",smsKey="";
    private boolean password,busy,verifying;
    private static long resendAt;
    private GT3GeetestUtils gt;
    private int attempt;
    private final Runnable tick=this::update;
    static Intent intent(Context c,boolean pwd){
        return new Intent(c,LoginActivity.class).putExtra("passwordMode",pwd);
    }
    private int dp(int v){return Math.round(getResources().getDisplayMetrics().density*v);}
    private GradientDrawable bg(int color){
        GradientDrawable g=new GradientDrawable();g.setColor(color);g.setCornerRadius(dp(5));return g;
    }
    private TextView text(String label,int size,int color,boolean bold){
        TextView v=new TextView(this);v.setText(label);v.setTextColor(color);v.setTextSize(size);
        if(bold)v.setTypeface(Typeface.DEFAULT_BOLD);
        v.setGravity(Gravity.CENTER_VERTICAL);return v;
    }
    private TextView button(String label,int color,int fill,View.OnClickListener action){
        TextView v=text(label,15,color,true);v.setGravity(Gravity.CENTER);v.setBackground(bg(fill));
        v.setOnClickListener(action);v.setFocusable(true);return v;
    }
    private void row(LinearLayout parent,View child,int height,int gap){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(-1,height<0?-2:dp(height));
        p.topMargin=dp(gap);parent.addView(child,p);
    }
    private void pair(LinearLayout parent,View a,View b,int width,int gap){
        LinearLayout h=new LinearLayout(this);
        h.addView(a,new LinearLayout.LayoutParams(width<0?dp(-width):0,-1,width<0?0:1));
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(width>0?dp(width):0,-1,width>0?0:1);
        p.leftMargin=dp(8);h.addView(b,p);row(parent,h,50,gap);
    }
    private EditText field(String hint,int type,int length){
        EditText e=new EditText(this);e.setTextSize(16);e.setTextColor(INK);e.setHintTextColor(MUTED);
        e.setSingleLine();e.setHint(hint);e.setInputType(type);e.setBackground(bg(sheet.field));
        e.setPadding(dp(12),0,dp(8),0);e.setFilters(new InputFilter[]{new InputFilter.LengthFilter(length)});
        e.setSaveEnabled(false);return e;
    }
    @Override protected void onCreate(Bundle state){
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        password=getIntent().getBooleanExtra("passwordMode",false);
        sheet=new LoginSheet(this,password?2:1,()->busy);
        BLUE=sheet.accent;INK=sheet.ink;MUTED=sheet.muted;
        LinearLayout box=sheet.panel;
        swap=sheet.tabs[password?1:2];scan=sheet.tabs[0];
        row(box,text(password?"哔哩哔哩账号":"手机号码",14,INK,true),-1,21);
        if(password){
            user=field("手机号或邮箱",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_EMAIL_ADDRESS,128);
            secret=field("请输入密码",InputType.TYPE_CLASS_TEXT|InputType.TYPE_TEXT_VARIATION_PASSWORD,128);
            user.setAutofillHints(View.AUTOFILL_HINT_USERNAME);secret.setAutofillHints(View.AUTOFILL_HINT_PASSWORD);
            decorate(user,R.drawable.ic_person);decorate(secret,R.drawable.ic_lock);
            row(box,user,50,8);row(box,text("密码",14,INK,true),-1,18);
            FrameLayout pass=new FrameLayout(this);pass.addView(secret,new FrameLayout.LayoutParams(-1,-1));
            secret.setPadding(dp(12),0,dp(45),0);
            ImageButton eye=new ImageButton(this);eye.setBackgroundColor(Color.TRANSPARENT);
            eye.setImageDrawable(sheet.icon(R.drawable.ic_eye,20,MUTED));eye.setContentDescription("显示密码");
            eye.setOnClickListener(v->{
                if(busy)return;
                boolean visible=secret.getTransformationMethod()==null;
                secret.setTransformationMethod(visible?android.text.method.PasswordTransformationMethod.getInstance():null);
                secret.setSelection(secret.length());
                eye.setContentDescription(visible?"显示密码":"隐藏密码");eye.setColorFilter(visible?MUTED:BLUE);
            });
            pass.addView(eye,new FrameLayout.LayoutParams(dp(45),-1,Gravity.END));row(box,pass,50,8);
        }else{
            region=button("+86 ▾",INK,sheet.field,v->chooseRegion());
            user=field("请输入手机号",InputType.TYPE_CLASS_NUMBER,15);
            secret=field("6 位验证码",InputType.TYPE_CLASS_NUMBER,6);
            secret.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
            user.addTextChangedListener(new TextWatcher(){
                public void beforeTextChanged(CharSequence s,int start,int count,int after){}
                public void onTextChanged(CharSequence s,int start,int before,int count){invalidateCode();}
                public void afterTextChanged(Editable e){}
            });
            send=button("获取验证码",BLUE,sheet.pale,v->begin(true));
            pair(box,region,user,-79,8);
            row(box,text("短信验证码",14,INK,true),-1,18);
            pair(box,secret,send,108,8);
        }
        user.setImeOptions(EditorInfo.IME_ACTION_NEXT);
        secret.setImeOptions(EditorInfo.IME_ACTION_DONE);
        secret.setOnEditorActionListener((v,id,event)->{
            if(id!=EditorInfo.IME_ACTION_DONE)return false;
            begin(false);return true;
        });
        consent=new CheckBox(this);consent.setText("我已阅读并同意");
        consent.setButtonTintList(android.content.res.ColorStateList.valueOf(BLUE));
        consent.setTextColor(MUTED);consent.setTextSize(13);
        LinearLayout terms=new LinearLayout(this);terms.setGravity(Gravity.CENTER_VERTICAL);
        terms.addView(consent,new LinearLayout.LayoutParams(-2,-2));
        TextView rules=button("用户协议",BLUE,0,v->open("https://www.bilibili.com/protocal/licence.html"));
        TextView privacy=button("隐私政策",BLUE,0,v->open("https://www.bilibili.com/blackboard/privacy-pc.html"));
        rules.setTextSize(13);privacy.setTextSize(13);
        terms.addView(rules,new LinearLayout.LayoutParams(0,dp(44),1));
        terms.addView(privacy,new LinearLayout.LayoutParams(0,dp(44),1));
        row(box,terms,-1,9);
        login=button("登录",Color.WHITE,sheet.brand,v->begin(false));row(box,login,49,5);
        notice=text("",14,MUTED,false);notice.setGravity(Gravity.CENTER);notice.setMinHeight(dp(28));row(box,notice,-1,5);
        sheet.note((password?"":"未注册的手机号可能会自动注册。")+"登录请求发送至哔哩哔哩，人机验证由极验提供。");
        update();
    }
    private void decorate(EditText e,int id){
        e.setCompoundDrawables(sheet.icon(id,19,MUTED),null,null,null);e.setCompoundDrawablePadding(dp(9));
    }
    private void open(String url){
        try{startActivity(new Intent(Intent.ACTION_VIEW,Uri.parse(url)));}
        catch(ActivityNotFoundException e){error("请先安装浏览器");}
    }
    private void chooseRegion(){
        new AlertDialog.Builder(this).setTitle("国家或地区").setItems(REGIONS,(d,i)->{
            if(i<DIAL.length){setRegion(DIAL[i]);return;}
            EditText e=field("国际区号，如 81",InputType.TYPE_CLASS_NUMBER,4);
            new AlertDialog.Builder(this).setTitle("其他区号").setView(e).setNegativeButton("取消",null)
                .setPositiveButton("确定",(a,b)->{
                    String value=e.getText().toString();
                    if(value.matches("[1-9][0-9]{0,3}"))setRegion(value);else error("请输入有效区号");
                }).show();
        }).show();
    }
    private void setRegion(String value){
        if(!value.equals(cid)){cid=value;region.setText("+"+value+" ▾");invalidateCode();}
    }
    private void invalidateCode(){smsKey="";secret.setText("");notice.setText("");update();}
    private void enable(View v,boolean on){v.setEnabled(on);v.setAlpha(on?1f:.55f);}
    private void update(){
        enable(user,!busy);enable(secret,!busy);enable(login,!busy);enable(consent,!busy);
        enable(swap,!busy);enable(scan,!busy);
        if(password)return;
        enable(region,!busy);
        ui.removeCallbacks(tick);
        long seconds=(resendAt-SystemClock.elapsedRealtime()+999)/1000;
        enable(send,!busy&&seconds<=0);
        send.setText(seconds>0?seconds+" 秒后重发":smsKey.isEmpty()?"获取验证码":"重新发送");
        if(seconds>0)ui.postDelayed(tick,1000);
    }
    private void status(String s){notice.setTextColor(BLUE);notice.setText(s);}
    private void error(String s){notice.setTextColor(sheet.paper==Color.WHITE?0xffb52932:0xffff9d8a);notice.setText(s);}
    private boolean valid(int id){return id==attempt&&!isDestroyed()&&!isFinishing();}
    private void begin(boolean sending){
        if(busy || (sending&&SystemClock.elapsedRealtime()<resendAt))return;
        String name=user.getText().toString().trim();
        if(name.isEmpty()){error(password?"请输入账号":"请输入手机号");return;}
        if(!password&&!name.matches(cid.equals("86")?"1[0-9]{10}":"[0-9]{4,15}")){error("请检查手机号和区号");return;}
        if(!password&&!sending&&smsKey.isEmpty()){error("请先获取验证码");return;}
        if(!sending&&(password?secret.length()==0:secret.length()!=6)){error(password?"请输入密码":"请输入 6 位验证码");return;}
        if(!consent.isChecked()){error("请先阅读并同意用户协议与隐私政策");return;}
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(secret.getWindowToken(),0);
        busy=true;update();final int id=++attempt;
        if(password||sending){
            status("正在准备人机验证…");
            work(id,Passport::challenge,c->verify(id,c,name));
        }else{
            status("正在登录…");
            String key=smsKey,code=secret.getText().toString(),dial=cid;
            work(id,()->Passport.sms(dial,name,code,key),r->save(id,r));
        }
    }
    private interface Done<T>{void accept(T result);}
    private <T> void work(int id,Callable<T> job,Done<T> done){
        io.execute(()->{
            try{
                T result=job.call();
                ui.post(()->{if(valid(id))done.accept(result);});
            }catch(Exception e){
                String msg=e instanceof Passport.Failure?e.getMessage():"网络或登录服务异常，请稍后再试";
                ui.post(()->fail(id,msg));
            }
        });
    }
    private void fail(int id,String msg){
        if(!valid(id))return;
        attempt++;busy=false;verifying=false;
        if(gt!=null)gt.dismissGeetestDialog();
        update();error(msg);
    }
    private void verify(int id,Passport.Challenge c,String name){
        if(!hasWindowFocus()){fail(id,"请在前台重新验证");return;}
        if(gt!=null)gt.destory();
        gt=null;
        try{setupVerification(id,c,name);}catch(RuntimeException e){fail(id,"无法启动人机验证，请重试或扫码登录");}
    }
    private void setupVerification(int id,Passport.Challenge c,String name){
        gt=new GT3GeetestUtils(this);
        GT3ConfigBean cfg=new GT3ConfigBean();
        cfg.setPattern(1);cfg.setCanceledOnTouchOutside(false);cfg.setReleaseLog(false);
        cfg.setGetRequestProtocol(GT3Protocol.HTTPS);cfg.setLang("zh-cn");cfg.setTimeout(12000);cfg.setWebviewTimeout(15000);
        cfg.setListener(new GT3Listener(){
            @Override public void onButtonClick(){
                if(valid(id)&&verifying){cfg.setApi1Json(c.config);gt.getGeetest();}
            }
            @Override public void onDialogResult(String answer){
                ui.post(()->{
                    if(!valid(id)||!verifying)return;
                    verifying=false;
                    if(password){
                        status("正在登录…");
                        String pwd=secret.getText().toString();
                        work(id,()->Passport.password(name,pwd,c,answer),r->save(id,r));
                    }else{
                        status("正在发送验证码…");
                        String dial=cid;
                        work(id,()->Passport.send(dial,name,c,answer),key->{
                            attempt++;gt.showSuccessDialog();smsKey=key;secret.setText("");
                            resendAt=SystemClock.elapsedRealtime()+60000;
                            busy=false;update();status("验证码已发送，请查收短信");secret.requestFocus();
                        });
                    }
                });
            }
            private void abort(String msg){ui.post(()->{if(verifying)fail(id,msg);});}
            @Override public void onClosed(int reason){abort("已取消验证");}
            @Override public void onFailed(GT3ErrorBean e){abort("验证加载失败，请检查网络后重试");}
            @Override public void onSuccess(String r){}
            @Override public void onStatistics(String r){}
            @Override public void onReceiveCaptchaCode(int code){}
        });
        verifying=true;status("请完成人机验证");
        gt.init(cfg);gt.startCustomFlow();
        ui.postDelayed(()->{if(verifying)fail(id,"验证超时，请重试");},120000);
    }
    private void save(int id,Passport.Login login){
        if(password&&gt!=null)gt.showSuccessDialog();
        secret.setText("");status("正在保存登录状态…");
        work(id,()->{login.save();return true;},ok->{setResult(RESULT_OK);finish();});
    }
    @Override public void onConfigurationChanged(Configuration c){
        super.onConfigurationChanged(c);if(gt!=null)gt.changeDialogLayout();
    }
    @Override protected void onDestroy(){
        attempt++;io.shutdownNow();ui.removeCallbacksAndMessages(null);
        if(gt!=null)gt.destory();
        super.onDestroy();
    }
}

package cn.bilidown.mobile;

import org.json.*;
import java.net.*;
import java.util.*;
import java.security.MessageDigest;

final class Catalog {
    static JSONObject api(String path) throws Exception {return BiliApi.query(path,BiliApi.SITE);}
    static JSONObject season(String ref) throws java.io.IOException,JSONException {
        boolean course=ref.startsWith("course");
        String id=ref.replace("course","");
        if(id.startsWith("md")) id="ss"+BiliApi.query("https://api.bilibili.com/pgc/review/user?media_id="+id.substring(2),BiliApi.SITE)
                .getJSONObject("media").getString("season_id");
        String type=course?"pugv":"pgc";
        String key=id.startsWith("ep")?"ep_id":"season_id";
        JSONObject d=BiliApi.query("https://api.bilibili.com/"+type+"/view/web/season?"+key+"="+id.substring(2),BiliApi.SITE);
        JSONArray eps=d.getJSONArray("episodes"),pages=new JSONArray();
        int selected=-1;
        for(int i=0;i<eps.length();i++){
            JSONObject e=eps.getJSONObject(i);
            long ep=e.optLong("id",e.optLong("ep_id"));
            if(ep<=0 || e.optLong("cid")<=0)continue;
            if(id.equals("ep"+ep))selected=pages.length();
            pages.put(new JSONObject().put("ep",ep).put("cid",e.getLong("cid")).put("bvid",e.optString("bvid"))
                    .put("cover",e.optString("cover")).put("duration",course?e.optLong("duration"):e.optLong("duration")/1000).put("part",(e.optString("title",String.valueOf(i+1))+" "+e.optString("long_title")).trim()));
        }
        if(pages.length()==0 || (id.startsWith("ep")&&selected<0))throw new BiliApi.Problem("未找到该分集，可能需要登录或访问权限");
        JSONObject up=d.optJSONObject("owner");
        if(up==null)up=d.optJSONObject("up_info");
        if(up==null)up=d.optJSONObject("up");
        JSONObject owner=null;
        if(up!=null){
            owner=new JSONObject().put("name",up.isNull("name")?up.opt("uname"):up.opt("name"))
                    .put("mid",up.optLong("mid")).put("face",up.isNull("face")?up.opt("avatar"):up.opt("face"));
        }
        return new JSONObject().put("owner",owner).put("bvid",ref).put("pic",d.optString("cover")).put("title",d.optString("title",ref))
                .put("pages",pages).put("kind",type).put("selected",Math.max(0,selected));
    }
    static JSONObject job(JSONObject data,int index,int quality,String mode) throws JSONException {
        JSONObject p=data.getJSONArray("pages").getJSONObject(index);
        String title=data.getString("title");
        if(data.getJSONArray("pages").length()>1)title+=" - P"+(index+1)+" "+p.optString("part");
        return new JSONObject().put("title",title).put("mode",mode).put("bv",p.optString("bvid",data.getString("bvid")))
                .put("cid",p.getLong("cid")).put("kind",data.optString("kind")).put("ep",p.optLong("ep"))
                .put("pic",data.optString("pic")).put("series",data.getJSONArray("pages").length()>1?data.optString("title"):"").put("qn",quality).put("author",data.optJSONObject("owner")==null?"":data.optJSONObject("owner").optString("name"));
    }
    static JSONObject dash(JSONObject item) throws Exception {
        JSONObject d=BiliApi.play(item,true);
        if(d.optJSONObject("dash")==null)throw new BiliApi.Problem("这个视频未提供分离音视频流");
        return d.getJSONObject("dash");
    }
    static JSONObject best(JSONArray a,int qn,String codec,boolean audio) throws Exception {
        JSONObject best=null;
        long great=Long.MIN_VALUE;
        for(int i=0;i<a.length();i++){
            JSONObject v=a.getJSONObject(i);
            int id=v.optInt("id");
            if(v.has("drm") || v.optBoolean("is_drm") || id<=0)continue;
            String codecs=v.optString("codecs");
            long score=audio ? v.optLong("bandwidth") : (id==qn?100000:id<=qn?10000+id:-id)*1000000000L
                    +(codecs.startsWith(codec)?100000000L:codecs.startsWith("avc")?50000000L:0)+v.optLong("bandwidth");
            if(score>great){best=v;great=score;}
        }
        if(best==null)throw new BiliApi.Problem("未找到可用的音视频流");
        return best;
    }
    static JSONObject user() throws Exception {
        JSONObject d=api("web-interface/nav");
        if(!d.optBoolean("isLogin"))throw new BiliApi.NotLoggedIn();
        return d;
    }
    private static String key(String image) {return image.substring(image.lastIndexOf('/')+1,image.lastIndexOf('.'));}
    // Use the same query field order and mixin index as core/infra/wbi_sign.py.
    static String space(String uid,int page) throws Exception {
        JSONObject nav=new JSONObject(new String(BiliApi.get(new URL("https://api.bilibili.com/x/web-interface/nav"),BiliApi.SITE,1024*1024),"UTF-8"));
        JSONObject img=nav.getJSONObject("data").getJSONObject("wbi_img");
        String keys=key(img.getString("img_url"))+key(img.getString("sub_url"));
        StringBuilder mix=new StringBuilder();
        for(int i:new int[]{46,47,18,2,53,8,23,32,15,50,10,31,58,3,45,35,27,43,5,49,33,9,42,19,29,28,14,39,12,38,41,13})
            mix.append(keys.charAt(i));
        String query="mid="+uid+"&order=pubdate&pn="+page+"&ps=30&wts="+(System.currentTimeMillis()/1000);
        StringBuilder sig=new StringBuilder();
        for(byte b:MessageDigest.getInstance("MD5").digest((query+mix).getBytes("UTF-8"))) sig.append(String.format(Locale.ROOT,"%02x",b&255));
        return "space/wbi/arc/search?"+query+"&w_rid="+sig;
    }
    static VideoPages.Page videos(String id,boolean favorites,int page,String cursor) throws Exception {
        VideoPages.Page result=new VideoPages.Page();
        String ref="https://space.bilibili.com/"+id;
        JSONArray rows=null;
        if(favorites){
            JSONObject data=api("v3/fav/resource/list?media_id="+id+"&pn="+page+"&ps=20");
            rows=data.optJSONArray("medias");
            if(rows==null)rows=new JSONArray();
            result.more=data.optBoolean("has_more",rows.length()==20);
        }else if(page==1 || cursor!=null){
            String path="https://app.biliapi.com/x/v2/space/archive/cursor?vmid="+id+
                "&order=pubdate&ps=30&platform=web&mobi_app=web&pn=1&pn_policy=1&c_locale=zh_CN&s_locale=zh_CN";
            if(cursor!=null)path+="&aid="+cursor;
            try {
                JSONObject data=BiliApi.query(path,ref);
                rows=data.getJSONArray("item");
                if(data.optBoolean("has_next")&&rows.length()>0){
                    String next=rows.getJSONObject(rows.length()-1).optString("param");
                    if(next.matches("[0-9]+")){result.cursor=next;result.more=true;}
                }
            }catch(java.io.IOException | JSONException unavailable){
                if(page>1)throw unavailable;
                rows=null;
            }
        }
        if(rows==null){
            JSONObject data=BiliApi.query(space(id,page),ref+"/video");
            rows=data.getJSONObject("list").getJSONArray("vlist");
            JSONObject info=data.optJSONObject("page");
            int total=info==null?-1:info.optInt("count",-1);
            result.more=total>=0?page*30<total:rows.length()>=30;
        }
        for(int i=0;i<rows.length();i++){
            JSONObject v=rows.optJSONObject(i);
            if(v!=null)result.add(v.optString("bvid"),v.optString("param",v.optString("aid")),v.optString("title"),v.optString("cover",v.optString("pic")));
        }
        return result;
    }
    static JSONArray folders() throws Exception {
        return api("v3/fav/folder/created/list-all?up_mid="+user().getLong("mid")).getJSONArray("list");
    }
    static JSONArray subtitles(JSONObject j) throws Exception {
        String q="player/v2?cid="+j.getLong("cid")+"&bvid="+j.getString("bv");
        return api(q).getJSONObject("subtitle").getJSONArray("subtitles");
    }
    static JSONArray emoji() throws Exception {
        JSONObject data=api("emote/user/panel/web?business=reply");
        return data.getJSONArray("packages");
    }
    static JSONObject live(String path) throws Exception {
        return BiliApi.query("https://api.live.bilibili.com/"+path,"https://live.bilibili.com/");
    }
    static JSONObject room(String id) throws Exception {
        return live("room/v1/Room/get_info?room_id="+id);
    }
    static JSONArray replay(String uid,int page) throws Exception {
        return live("xlive/web-room/v1/videoService/GetOtherSliceList?live_uid="+uid+"&time_range=3&page="+page+"&page_size=30").getJSONArray("replay_info");
    }
    static JSONObject song(String sid) throws Exception {
        return api("https://www.bilibili.com/audio/music-service-c/web/song/info?sid="+sid);
    }
    static JSONObject track(String sid,int quality) throws Exception {
        return api("https://www.bilibili.com/audio/music-service-c/web/url?sid="+sid+"&quality="+quality+"&privilege=2");
    }
}

package cn.bilidown.mobile;

import android.content.Context;
import org.json.*;

final class History {
    static JSONArray read(Context ctx,String key) {
        try {
            return new JSONArray(ctx.getSharedPreferences("local",0).getString(key,"[]"));
        } catch(JSONException ignored) { return new JSONArray(); }
    }
    static synchronized void record(Context ctx,String key,JSONObject row) {
        JSONArray prev=read(ctx,key),next=new JSONArray().put(row);
        int max=key.equals("downloads") ? 100 : 12;
        for(int i=0;i<prev.length() && next.length()<max;i++) {
            JSONObject obj=prev.optJSONObject(i);
            if(obj!=null && !row.optString("link","").equals(obj.optString("link","-"))) next.put(obj);
        }
        ctx.getSharedPreferences("local",0).edit().putString(key,next.toString()).apply();
    }
    static synchronized void clear(Context ctx,String key) {
        ctx.getSharedPreferences("local",0).edit().remove(key).apply();
    }
}

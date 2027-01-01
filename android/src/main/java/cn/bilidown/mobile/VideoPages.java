package cn.bilidown.mobile;

import java.util.*;

/** Keep only display data. Mutate the collection on the UI thread. */
final class VideoPages {
    static final class Page {
        final Map<String,String> covers=new HashMap<>();
        final LinkedHashMap<String,String> items=new LinkedHashMap<>();
        boolean more;
        String cursor;
        void add(String bv,String aid,String title){add(bv,aid,title,"");}
        void add(String bv,String aid,String title,String cover){
            String link=bv!=null && bv.matches("BV[A-Za-z0-9]{10}") ? bv :
                aid!=null && aid.matches("[1-9][0-9]*") ? "av"+aid : "";
            if(!link.isEmpty()&&cover!=null&&!cover.isEmpty())covers.put(link,cover);
            if(!link.isEmpty())items.putIfAbsent(link,title==null||title.isEmpty()?link:title);
        }
    }
    private final List<Page> pages=new ArrayList<>();
    private final Set<String> cursors=new HashSet<>();
    final Map<String,String> covers=new HashMap<>();
    final Map<String,String> all=new LinkedHashMap<>();
    boolean more=true;
    int size(){return pages.size();}
    String cursor(){return pages.isEmpty()?null:pages.get(size()-1).cursor;}
    Map<String,String> items(int pn){return pn==0?all:pages.get(pn-1).items;}
    boolean append(Page page){
        if(!more)return false;
        int before=all.size();
        for(Map.Entry<String,String> item:page.items.entrySet())all.putIfAbsent(item.getKey(),item.getValue());
        // A repeated page or cursor must not trigger endless requests.
        if(before==all.size()){more=false;return false;}
        covers.putAll(page.covers);
        pages.add(page);
        more=page.more && (page.cursor==null || cursors.add(page.cursor));
        return true;
    }
}

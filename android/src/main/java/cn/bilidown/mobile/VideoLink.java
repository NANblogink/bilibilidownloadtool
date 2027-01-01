package cn.bilidown.mobile;

import java.net.URI;
import java.util.Locale;
import java.util.regex.*;

final class VideoLink {
    private static final String ID = "(BV[A-Za-z0-9]{10}|av[1-9][0-9]{0,18})";
    private static final Pattern URL = Pattern.compile("(?i)(?<![a-z0-9_./@:-])(?:https?://)?(?:(?:www\\.|m\\.)?bilibili\\.com|b23\\.tv|bili(?:22|23|33|2233)\\.cn)/[a-z0-9%_?&=+./~#-]+");
    private static final Pattern PATH = Pattern.compile("(?i)^/video/" + ID + "/?$");
    private static final Pattern RAW = Pattern.compile("(?i)^" + ID + "(?:\\?p=([0-9]+))?$");
    private static final Pattern EP=Pattern.compile("(?i)^(ss|ep|md|coursess|courseep)[1-9][0-9]{0,17}$");
    private static final Pattern PAGE = Pattern.compile("(?:^|&)p=([^&]*)");
    final String code;
    final int page;
    final URI shortUrl;

    private VideoLink(String code, int page, URI shortUrl) {
        this.code = code;
        this.page = page;
        this.shortUrl = shortUrl;
    }
    private static int number(String s) {
        if (s == null) return 1;
        if (!s.matches("[1-9][0-9]{0,5}")) throw new IllegalArgumentException("分 P 编号无效");
        return Integer.parseInt(s);
    }
    private static VideoLink video(String id, int part) {
        String prefix = id.regionMatches(true, 0, "bv", 0, 2) ? "BV" : "av";
        return new VideoLink(prefix + id.substring(2), part, null);
    }
    private static final Pattern APP = Pattern.compile("(?i)(?<![a-z0-9_./@:-])bilibili://(video|space|live|bangumi|cheese|music|uper)/([a-z0-9_?&=+./~#-]+)");
    static String normalize(String value) {
        String s=value==null?"":value.trim();
        Matcher m=APP.matcher(s);
        if(!m.find())return s;
        URI uri=URI.create(m.group());
        String path=uri.getPath().replaceFirst("^/","").replaceFirst("/$","");
        Matcher p=PAGE.matcher(uri.getQuery()==null?"":uri.getQuery());
        String suffix=p.find()?"?p="+number(p.group(1)):"";
        String host=m.group(1).toLowerCase(Locale.ROOT);
        switch(host){
            case "video":
                if(path.matches("[1-9][0-9]{0,17}"))path="av"+path;
                return path+suffix;
            case "uper":case "space":
                if(path.matches("[0-9]+"))return "https://space.bilibili.com/"+path;
                break;
            case "live":
                if(path.matches("[0-9]+"))return "https://live.bilibili.com/"+path;
                break;
            case "cheese":case "bangumi":
                path=path.replaceFirst("^play/","").replaceFirst("^season/","ss").replaceFirst("^episode/","ep");
                if(path.matches("(ss|ep)[0-9]+"))return (host.equals("cheese")?"course":"")+path;
                break;
            case "music":
                if(path.matches("(detail/)?[0-9]+"))return "au"+path.replace("detail/","");
        }
        throw new IllegalArgumentException("不支持此客户端链接，请使用视频详情页分享");
    }
    static VideoLink parse(String input) {
        String s = normalize(input);
        if(EP.matcher(s).matches())return new VideoLink(s.toLowerCase(Locale.ROOT),1,null);
        Matcher raw = RAW.matcher(s);
        if (raw.matches()) return video(raw.group(1), number(raw.group(2)));
        Matcher url = URL.matcher(s);
        if (!url.find()) throw new IllegalArgumentException("请粘贴 B 站视频链接、BV 号或 AV 号");
        String text = url.group().replaceFirst("(?i)^https?://", "").replaceFirst("[.]+$", "");
        return fromUri(URI.create("https://" + text));
    }
    static VideoLink fromUri(URI uri) {
        String host = String.valueOf(uri.getHost()).toLowerCase(Locale.ROOT);
        if (uri.getRawUserInfo() != null || uri.getPort() != -1 || !"https".equalsIgnoreCase(uri.getScheme()))
            throw new IllegalArgumentException("无效的分享链接");
        if (host.equals("b23.tv") || host.matches("bili(?:22|23|33|2233)\\.cn")) return new VideoLink(null, 1, uri);
        if (host.equals("bilibili.com") || host.equals("www.bilibili.com") || host.equals("m.bilibili.com")) {
            String pth=uri.getPath().replaceFirst("^/mobile/video/","/video/");
            if(pth.matches("/(bangumi/(play|media)|cheese/play)/(ss|ep|md)[1-9][0-9]{0,17}/?")){
                String id=pth.replaceFirst(".*/(?=(ss|ep|md))","").replace("/","");
                return new VideoLink((pth.startsWith("/cheese/")?"course":"")+id,1,null);
            }
            Matcher path = PATH.matcher(pth);
            if (path.matches()) {
                Matcher p = PAGE.matcher(uri.getQuery() == null ? "" : uri.getQuery());
                return video(path.group(1), p.find() ? number(p.group(1)) : 1);
            }
        }
        throw new IllegalArgumentException("请粘贴投稿、番剧或课程详情页链接");
    }
}

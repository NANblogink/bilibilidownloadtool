package cn.bilidown.mobile;

import java.net.*;
import java.io.*;
import java.util.regex.*;
import java.util.concurrent.*;
import java.util.concurrent.atomic.*;

final class Transfer {
    interface Source { HttpGet open(int attempt,String range,String tag,HttpGet.Watch watch) throws IOException; }
    interface Progress { void update(long received, long total); }
    private static final Pattern RANGE=Pattern.compile("bytes (\\d+)-(\\d+)/(\\d+)");
    volatile boolean cancelled;
    volatile HttpURLConnection current;
    private static final class Invalid extends IOException {
        Invalid(String message) { super(message); }
    }

    /** Parallel mode requires a known length and a strong file validator. */
    boolean ranges(Source source,File target,long total,int threads,Progress progress)throws IOException{
        if(threads<2 || total<4L*1024*1024 || cancelled)return false;
        String tag;
        try(HttpGet response=source.open(0,"bytes=0-11",null,null)){
            HttpURLConnection probe=response.connection;
            if(response.status!=206 || !("bytes 0-11/"+total).equals(probe.getHeaderField("Content-Range")))return false;
            tag=probe.getHeaderField("ETag");
            if(tag==null || tag.startsWith("W/"))return false;
            try(DataInputStream in=new DataInputStream(probe.getInputStream())){
                byte[] b=new byte[12];in.readFully(b);
                if(b[4]!='f'||b[5]!='t'||b[6]!='y'||b[7]!='p')return false;
            }
        } catch(IOException e){return false;}

        ExecutorService pool=Executors.newFixedThreadPool(threads);
        AtomicLong received=new AtomicLong();
        AtomicBoolean failed=new AtomicBoolean();
        CountDownLatch latch=new CountDownLatch(threads);
        final String etag=tag;
        for(int i=0;i<threads;i++){
            final long start=total*i/threads,end=total*(i+1)/threads-1;
            pool.execute(()->{
                long pos=start;
                try(RandomAccessFile out=new RandomAccessFile(target,"rw")){
                    out.seek(pos);
                    byte[] buf=new byte[65536];
                    for(int attempt=0;attempt<4 && pos<=end && !failed.get() && !cancelled;attempt++){
                        try(HttpGet response=source.open(attempt,"bytes="+pos+"-"+end,etag,null)){
                            HttpURLConnection c=response.connection;
                            if(response.status!=206 || !etag.equals(c.getHeaderField("ETag")) ||
                                    !("bytes "+pos+"-"+end+"/"+total).equals(c.getHeaderField("Content-Range")))continue;
                            try(InputStream input=c.getInputStream()){
                                while(!failed.get() && !cancelled && pos<=end){
                                    int n=input.read(buf,0,(int)Math.min(buf.length,end-pos+1));
                                    if(n<0)break;
                                    out.write(buf,0,n);pos+=n;
                                    synchronized(received){progress.update(received.addAndGet(n),total);}
                                }
                            }
                        }catch(IOException e){out.seek(pos);}

                    }
                }catch(IOException ex){failed.set(true);}
                finally{if(pos<=end)failed.set(true);latch.countDown();}
            });
        }
        pool.shutdown();
        boolean interrupted=false;
        for(;;)try{latch.await();break;}catch(InterruptedException e){interrupted=true;cancelled=true;}
        if(interrupted)Thread.currentThread().interrupt();
        if(cancelled)throw new InterruptedIOException();
        if(failed.get()||received.get()!=total)throw new IOException("分段下载失败，请切换为单线程或重试");
        return true;
    }

    void copy(Source source, OutputStream out, long expected, Progress progress) throws IOException {
        byte[] buf = new byte[128*1024];
        long received=0, total=expected;
        String validator=null;
        for(int attempt=0;attempt<4;attempt++) {
            if(cancelled) throw new InterruptedIOException();
            String range=received>0?"bytes="+received+"-":null;
            try(HttpGet response=source.open(attempt,range,received>0?validator:null,active->{
                current=active;
                if(cancelled)throw new InterruptedIOException();
            })){
                HttpURLConnection c=response.connection;
                int status=response.status;
                if(status>=500 && status<=599) throw new IOException("服务器暂时不可用");
                if(status!=200 && status!=206) throw new Invalid("下载请求失败（HTTP "+status+"），请重新解析");
                String etag=c.getHeaderField("ETag");
                if(received>0 && validator!=null && etag!=null && !validator.equals(etag))
                    throw new Invalid("视频内容已变更，请重新解析");
                if(received==0 && etag!=null && !etag.startsWith("W/")) validator=etag;
                long length=c.getContentLengthLong();
                if(status==206) {
                    Matcher m=RANGE.matcher(String.valueOf(c.getHeaderField("Content-Range")));
                    if(!m.matches() || Long.parseLong(m.group(1))!=received
                            || Long.parseLong(m.group(2))!=Long.parseLong(m.group(3))-1)
                        throw new Invalid("续传位置异常，请重新下载");
                    long full=Long.parseLong(m.group(3));
                    if(total>0 && full!=total) throw new Invalid("视频大小已变化，请重新解析");
                    total=full;
                } else if(received>0) throw new Invalid("当前线路不支持续传，请重新下载");
                if(total<=0) total=length;
                if(total<=0 || (length>=0 && length!=total-received)) throw new Invalid("无法确认视频文件大小");
                try(InputStream in=new BufferedInputStream(c.getInputStream())) {
                    if(received==0) {
                        in.mark(12);
                        byte[] start=new byte[12];
                        new DataInputStream(in).readFully(start);
                        in.reset();
                        if(start[4]!='f'||start[5]!='t'||start[6]!='y'||start[7]!='p')
                            throw new Invalid("返回的文件不是 MP4 视频");
                    }
                    for(int n; (n=in.read(buf))!=-1;) {
                        if(cancelled) throw new InterruptedIOException();
                        if(received+n>total) throw new Invalid("视频长度不一致，请重新下载");
                        try { out.write(buf,0,n); }
                        catch(IOException ex) { throw new Invalid("无法写入文件，请检查可用空间"); }
                        received+=n;
                        progress.update(received,total);
                    }
                    if(received==total) return;
                    throw new EOFException();
                }
            } catch(Invalid e) {
                throw e;
            } catch(IOException e) {
                if(cancelled || attempt==3) throw e;
            } finally {
                current=null;

            }
            try { Thread.sleep(500L*(attempt+1)); }
            catch(InterruptedException e) { throw new InterruptedIOException(); }
        }
    }
}

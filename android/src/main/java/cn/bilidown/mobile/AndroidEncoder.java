package cn.bilidown.mobile;

import android.media.*;
import android.os.*;
import com.arthenica.ffmpegkit.*;
import org.json.JSONObject;
import java.io.*;
import java.nio.ByteBuffer;
import java.util.*;
import java.util.concurrent.*;

/** Decode and resize with FFmpeg, feed planar frames into a platform encoder.
 * The pipe provides back pressure, no raw video file is written to storage. */
final class AndroidEncoder {
    static String[] supported(){
        List<String> options=new ArrayList<>();
        for(String type:new String[]{"video/avc","video/hevc","video/av01","video/x-vnd.on2.vp9"})
            if(!candidates(type).isEmpty())options.add(type);
        options.add("mpeg4");
        return options.toArray(new String[0]);
    }
    static String label(String type){
        switch(type){
            case "video/avc":return "H.264";
            case "video/hevc":return "H.265";
            case "video/av01":return "AV1";
            case "video/x-vnd.on2.vp9":return "VP9";
            default:return "MPEG-4";
        }
    }
    private static List<MediaCodecInfo> candidates(String type){
        List<MediaCodecInfo> codecs=new ArrayList<>();
        for(MediaCodecInfo info:new MediaCodecList(MediaCodecList.REGULAR_CODECS).getCodecInfos()){
            if(!info.isEncoder()||info.isAlias())continue;
            try{
                for(int color:info.getCapabilitiesForType(type).colorFormats)
                    if(color==MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible){codecs.add(info);break;}
            }catch(IllegalArgumentException ignored){}
        }
        codecs.sort((a,b)->Boolean.compare(b.isHardwareAccelerated(),a.isHardwareAccelerated()));
        return codecs;
    }
    private static int[] size(File input,int maxWidth)throws Exception{
        MediaMetadataRetriever metadata=new MediaMetadataRetriever();
        try{
            metadata.setDataSource(input.getPath());
            int w=Integer.parseInt(metadata.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH));
            int h=Integer.parseInt(metadata.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT));
            String rotation=metadata.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_ROTATION);
            if("90".equals(rotation)||"270".equals(rotation)){int t=w;w=h;h=t;}
            int width=Math.min(w,maxWidth)&~1;
            int height=Math.round((float)h*width/w)&~1;
            if(width<16||height<16||height>4096)throw new IOException();
            return new int[]{width,height};
        }finally{metadata.release();}
    }
    static File run(DownloadService s,File dir,File input,JSONObject job)throws Exception{
        String type=job.getString("encoder");
        int fps=job.getInt("fps"),rate=Integer.parseInt(job.getString("bitrate").replace("k",""))*1000;
        int[] dim=size(input,job.getInt("width"));
        MediaFormat format=MediaFormat.createVideoFormat(type,dim[0],dim[1]);
        format.setInteger(MediaFormat.KEY_COLOR_FORMAT,MediaCodecInfo.CodecCapabilities.COLOR_FormatYUV420Flexible);
        format.setInteger(MediaFormat.KEY_FRAME_RATE,fps);
        format.setInteger(MediaFormat.KEY_BIT_RATE,rate);
        format.setInteger(MediaFormat.KEY_I_FRAME_INTERVAL,2);
        File track=new File(dir,"encoded.mp4");
        for(MediaCodecInfo candidate:candidates(type)){
            s.checkpoint();
            MediaCodec codec=null;
            try{
                codec=MediaCodec.createByCodecName(candidate.getName());
                codec.configure(format,null,null,MediaCodec.CONFIGURE_FLAG_ENCODE);
                codec.start();
                process(s,codec,input,track,dim[0],dim[1],fps,label(type)+(candidate.isHardwareAccelerated()?" 硬件":" 软件"));
                return track;
            }catch(Exception failure){
                s.checkpoint();
                Diagnostics.add(s,label(type)+" · "+candidate.getName()+" · "+failure.getClass().getSimpleName());
            }finally{if(codec!=null)codec.release();}
        }
        throw new BiliApi.Problem("设备无法使用所选编码，请降低参数或选择 MPEG-4");
    }
    private static void pack(Image image,byte[] frame,int width,int height){
        int offset=0;
        for(int k=0;k<3;k++){
            int w=k==0?width:width/2,h=k==0?height:height/2;
            Image.Plane plane=image.getPlanes()[k];
            ByteBuffer target=plane.getBuffer();
            int base=target.position();
            for(int y=0;y<h;y++){
                int pos=base+plane.getRowStride()*y;
                if(plane.getPixelStride()==1){target.position(pos);target.put(frame,offset,w);}
                else for(int x=0;x<w;x++)target.put(pos+x*plane.getPixelStride(),frame[offset+x]);
                offset+=w;
            }
        }
    }
    private static void process(DownloadService s,MediaCodec encoder,File input,File track,int w,int h,int fps,String name)throws Exception{
        MediaMuxer writer=new MediaMuxer(track.getPath(),MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4);
        ParcelFileDescriptor[] pipe=ParcelFileDescriptor.createPipe();
        CountDownLatch done=new CountDownLatch(1);
        FFmpegSession task=null;
        boolean ok=false;
        try(InputStream data=new BufferedInputStream(new ParcelFileDescriptor.AutoCloseInputStream(pipe[0]),131072)){
            String[] command={"-nostdin","-v","error","-protocol_whitelist","file,pipe","-i",input.getPath(),
                    "-an","-vf","scale="+w+":"+h+",fps="+fps,"-pix_fmt","yuv420p","-f","rawvideo","pipe:"+pipe[1].getFd()};
            task=FFmpegKit.executeWithArgumentsAsync(command,session->{
                try{pipe[1].close();}catch(Exception ignored){}
                done.countDown();
            });
            s.ffSession=task.getSessionId();s.revision++;
            if(s.transfer.cancelled)FFmpegKit.cancel(s.ffSession);
            byte[] yuv=new byte[w*h*3/2];
            MediaCodec.BufferInfo info=new MediaCodec.BufferInfo();
            int trackId=-1;
            long frames=0,limit=SystemClock.elapsedRealtime()+30000;
            boolean eof=false;
            while(true){
                s.checkpoint();
                if(SystemClock.elapsedRealtime()>limit)throw new IOException("编码器超时");
                int index=eof?-1:encoder.dequeueInputBuffer(10000);
                if(index>=0){
                    int read=0;
                    while(read<yuv.length){
                        int n=data.read(yuv,read,yuv.length-read);
                        if(n<0)break;
                        read+=n;
                    }
                    if(read==0)eof=true;
                    else{
                        if(read!=yuv.length)throw new EOFException();
                        Image image=encoder.getInputImage(index);
                        if(image==null)throw new IOException("编码器输入不可用");
                        pack(image,yuv,w,h);
                    }
                    encoder.queueInputBuffer(index,0,read,frames*1000000/fps,eof?MediaCodec.BUFFER_FLAG_END_OF_STREAM:0);
                    if(!eof)frames++;
                    s.detail=name+"编码 · "+frames/fps+" 秒";
                    limit=SystemClock.elapsedRealtime()+30000;
                }
                int out=encoder.dequeueOutputBuffer(info,eof?10000:0);
                if(out==MediaCodec.INFO_OUTPUT_FORMAT_CHANGED){
                    trackId=writer.addTrack(encoder.getOutputFormat());
                    writer.start();
                }else if(out>=0){
                    if(info.size>0 && (info.flags&MediaCodec.BUFFER_FLAG_CODEC_CONFIG)==0)
                        writer.writeSampleData(trackId,encoder.getOutputBuffer(out),info);
                    encoder.releaseOutputBuffer(out,false);
                    if((info.flags&MediaCodec.BUFFER_FLAG_END_OF_STREAM)!=0)break;
                }
            }
            if(!done.await(10,TimeUnit.SECONDS)||!ReturnCode.isSuccess(task.getReturnCode())||frames==0)throw new IOException();
            writer.stop();ok=true;
        }finally{
            if(!ok&&task!=null)FFmpegKit.cancel(task.getSessionId());
            if(task==null)pipe[1].close();
            s.ffSession=0;s.revision++;writer.release();
        }
    }
}

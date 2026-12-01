package com.quantmobile.mt5;
import android.content.*;
import org.json.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.UUID;
import java.util.Locale;

final class StrategyLibrary {
 private final File dir;
 private final SharedPreferences prefs;
 StrategyLibrary(Context c){dir=new File(c.getFilesDir(),"strategy_library");prefs=c.getSharedPreferences("strategy_library",0);}
 JSONArray list(){try{return new JSONArray(prefs.getString("index","[]"));}catch(Exception e){return new JSONArray();}}
 private void persist(JSONArray a)throws IOException{if(!prefs.edit().putString("index",a.toString()).commit())throw new IOException("保存索引失败");}
 static byte[] readBytes(InputStream in,int max)throws IOException{if(in==null)throw new IOException("无文件");ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] buf=new byte[4096];int n;while((n=in.read(buf))!=-1){if(out.size()+n>max)throw new IOException("文件超过1 MB限制");out.write(buf,0,n);}return out.toByteArray();}
 private File file(String id)throws IOException{if(id==null||!id.matches("[a-f0-9-]{36}"))throw new IOException("无效版本ID");return new File(dir,id+".bin");}
 byte[] bytes(String id)throws IOException{try(InputStream in=new FileInputStream(file(id))){return readBytes(in,1048576);}}
 private String digest(byte[] b)throws Exception{byte[] hash=MessageDigest.getInstance("SHA-256").digest(b);StringBuilder s=new StringBuilder();for(byte v:hash)s.append(String.format(Locale.ROOT,"%02x",v&255));return s.toString();}
 String add(String filename,byte[] bytes,String name,String kind,boolean compatible)throws Exception{if(bytes.length==0||bytes.length>1048576)throw new IOException("文件为空或超过1 MB");if(!dir.exists()&&!dir.mkdirs())throw new IOException("无法创建策略库");JSONArray a=list();String sha=digest(bytes);int version=1;for(int i=0;i<a.length();i++){JSONObject item=a.getJSONObject(i);if(sha.equals(item.optString("sha")))return item.getString("id");if(name.equals(item.optString("name")))version=Math.max(version,item.optInt("version")+1);}if(a.length()>=100)throw new IOException("策略库最多100份文件");String id=UUID.randomUUID().toString();File dst=file(id);try(FileOutputStream out=new FileOutputStream(dst)){out.write(bytes);out.getFD().sync();}JSONObject m=new JSONObject();m.put("id",id);m.put("name",name.length()>120?name.substring(0,120):name);m.put("filename",filename.replaceAll("[\\\\/\\p{Cntrl}]","_"));m.put("kind",kind);m.put("compatible",compatible);m.put("version",version);m.put("sha",sha);m.put("created",System.currentTimeMillis());a.put(m);try{persist(a);}catch(IOException e){dst.delete();throw e;}return id;}
 void remove(String id)throws Exception{JSONArray a=list(),next=new JSONArray();boolean found=false;for(int i=0;i<a.length();i++){JSONObject m=a.getJSONObject(i);if(id.equals(m.optString("id")))found=true;else next.put(m);}if(!found)throw new IOException("版本不存在");persist(next);file(id).delete();}
}

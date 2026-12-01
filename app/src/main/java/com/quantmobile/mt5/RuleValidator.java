package com.quantmobile.mt5;
import org.json.*;
final class RuleValidator {
 static final String EXAMPLE="{\"schema\":2,\"name\":\"示例：相对波幅趋势（非研究策略）\",\"symbol\":\"XAUUSD\",\"timeframe\":\"M5\",\"units\":1,\"direction\":\"both\",\"entry\":{\"streak\":2,\"range_lookback\":5,\"min_body_ratio\":0.5,\"breakout_lookback\":0},\"exit\":{\"reverse_bars\":1,\"stop_range_mult\":1,\"target_r\":2,\"max_bars\":12},\"risk\":{\"cooldown_bars\":1,\"max_session_loss\":10,\"cost_per_unit\":0.02}}";
 static void keys(JSONObject o,String... k)throws Exception{if(o.length()!=k.length)throw new Exception("字段数错误");for(String x:k)if(!o.has(x)||o.isNull(x))throw new Exception("缺少 "+x);}
 static void number(JSONObject o,String k,double lo,double hi,boolean integer)throws Exception{Object a=o.get(k);if(!(a instanceof Number))throw new Exception(k+" 必须是数字");double n=((Number)a).doubleValue();if(!Double.isFinite(n)||n<lo||n>hi||(integer&&(!(a instanceof Integer||a instanceof Long)||n!=Math.floor(n))))throw new Exception(k+" 超出范围");}
 static void validate(JSONObject p)throws Exception{
 keys(p,"schema","name","symbol","timeframe","units","direction","entry","exit","risk");number(p,"schema",2,2,true);
 for(String k:new String[]{"name","symbol","timeframe","direction"})if(!(p.get(k) instanceof String))throw new Exception(k+" 必须是文本");
 if(p.getString("name").trim().isEmpty()||p.getString("name").length()>80||!p.getString("symbol").matches("[A-Za-z0-9_.#-]{1,32}")||!p.getString("timeframe").matches("M1|M5|M15|H1|H4")||!p.getString("direction").matches("both|long|short"))throw new Exception("名称、品种、周期或方向无效");
 number(p,"units",.000001,100,false);
 JSONObject e=p.getJSONObject("entry"),x=p.getJSONObject("exit"),r=p.getJSONObject("risk");
 keys(e,"streak","range_lookback","min_body_ratio","breakout_lookback");number(e,"streak",1,5,true);number(e,"range_lookback",2,50,true);number(e,"min_body_ratio",0,5,false);number(e,"breakout_lookback",0,50,true);
 keys(x,"reverse_bars","stop_range_mult","target_r","max_bars");number(x,"reverse_bars",1,5,true);number(x,"stop_range_mult",.1,10,false);number(x,"target_r",0,20,false);number(x,"max_bars",1,500,true);
 keys(r,"cooldown_bars","max_session_loss","cost_per_unit");number(r,"cooldown_bars",0,100,true);number(r,"max_session_loss",.000001,1000000,false);number(r,"cost_per_unit",0,100,false);
 }
}

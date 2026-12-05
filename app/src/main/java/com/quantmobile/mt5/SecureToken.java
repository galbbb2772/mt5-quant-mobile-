package com.quantmobile.mt5;
import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import java.security.KeyStore;
import java.nio.charset.StandardCharsets;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/** Opt-in, endpoint-bound credential. No plaintext token in preferences or backups. */
final class SecureToken {
 private static final String ALIAS="QuantMobile.Token.v1";
 private final SharedPreferences prefs;
 SecureToken(Context c){prefs=c.getSharedPreferences("secure_connection",Context.MODE_PRIVATE);}
 private KeyStore store()throws Exception{KeyStore k=KeyStore.getInstance("AndroidKeyStore");k.load(null);return k;}
 private SecretKey key(boolean create)throws Exception{KeyStore k=store();if(k.containsAlias(ALIAS))return (SecretKey)k.getKey(ALIAS,null);if(!create)throw new IllegalStateException("Missing key");KeyGenerator g=KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES,"AndroidKeyStore");g.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build());return g.generateKey();}
 void save(String endpoint,String token)throws Exception{Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.ENCRYPT_MODE,key(true));c.updateAAD(endpoint.getBytes(StandardCharsets.UTF_8));byte[] enc=c.doFinal(token.getBytes(StandardCharsets.UTF_8));if(!prefs.edit().putString("endpoint",endpoint).putString("iv",Base64.encodeToString(c.getIV(),Base64.NO_WRAP)).putString("encrypted",Base64.encodeToString(enc,Base64.NO_WRAP)).commit())throw new IllegalStateException("Save failed");}
 String load(String endpoint)throws Exception{if(!prefs.contains("encrypted"))return null;if(!endpoint.equals(prefs.getString("endpoint",""))){clear();return null;}try{Cipher c=Cipher.getInstance("AES/GCM/NoPadding");c.init(Cipher.DECRYPT_MODE,key(false),new GCMParameterSpec(128,Base64.decode(prefs.getString("iv",""),Base64.NO_WRAP)));c.updateAAD(endpoint.getBytes(StandardCharsets.UTF_8));String token=new String(c.doFinal(Base64.decode(prefs.getString("encrypted",""),Base64.NO_WRAP)),StandardCharsets.UTF_8);if(token.length()<20)throw new IllegalStateException("Invalid key");return token;}catch(Exception e){clear();throw e;}}
 void clear(){prefs.edit().clear().commit();try{store().deleteEntry(ALIAS);}catch(Exception ignored){}}
}

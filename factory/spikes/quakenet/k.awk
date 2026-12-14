/^A /{
  nline++
  nv=nline
  ln=$0; gsub(/\r/, "", ln); gsub(/ +/, " ", ln); split(ln, ff, " ")
  tv=substr(ff[3], 3) + 0; xrv=substr(ff[4], 3) + 0; yrv=substr(ff[5], 3) + 0; zrv=substr(ff[6], 3)
  if(nline==1)t0v=tv
  kv=int((tv-t0v)/10000.0+0.5)
  if(nline>1){
    if(kv==kpv){repeats++; repnv[repeats]=kpv}
    else if(kv>kpv+1){skips++; sknv[skips]=kpv"->"kv}
  }
  kpv=kv
  offv=tv-kv*10000
  sov+=offv
  if(offv<o_min||nline==1)o_min=offv
  if(offv>o_max)o_max=offv
}
END{
  printf "lines=%d skips=%d repeats=%d\n", nline+0, skips, repeats
  s=""
  for(i=1;i<=skips&&i<=10;i++)s=s sknv[i]" "
  print "skips: " (s==""?"none":s)
  s=""
  for(i=1;i<=repeats&&i<=10;i++)s=s repnv[i]" "
  print "repeats: " (s==""?"none":s)
  printf "offset: mean=%.1f min=%d max=%d\n", sov/nline, o_min, o_max
}
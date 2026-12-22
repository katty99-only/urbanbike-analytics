# 串行下载剩余 7 个月（单连接带宽最优，支持断点续传与完整性跳过）
$raw  = 'D:\项目制作\UrbanBike-Analytics\data\raw'
$log  = 'D:\项目制作\UrbanBike-Analytics\reports\download_local.log'
$ua   = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)'
$jobs = [ordered]@{
  '202605' = @{ url = 'https://aka.doubaocdn.com/s/MfIx35WAaw'; size = 916981226 }
  '202606' = @{ url = 'https://aka.doubaocdn.com/s/BwVmqY1UYe'; size = 1051241498 }
  '202607' = @{ url = 'https://aka.doubaocdn.com/s/wvN5CKcF8e'; size = 974302094 }
  '202608' = @{ url = 'https://aka.doubaocdn.com/s/qXCwjv01rW'; size = 1024034405 }
  '202609' = @{ url = 'https://aka.doubaocdn.com/s/rAYx70RQjt'; size = 972151835 }
  '202610' = @{ url = 'https://aka.doubaocdn.com/s/0XUKaNAz5X'; size = 314905579 }
  '202611' = @{ url = 'https://aka.doubaocdn.com/s/msBrdz97Uo'; size = 232838857 }
}
foreach ($k in $jobs.Keys) {
  $dst = "$raw\$k-citibike-tripdata.zip"
  $exp = $jobs[$k].size
  if ((Test-Path $dst) -and (Get-Item $dst).Length -eq $exp) {
    Add-Content $log ("{0} SKIP {1} complete" -f (Get-Date -Format 'HH:mm:ss'), $k); continue
  }
  $t0 = Get-Date
  & curl.exe -sS -L --retry 6 --retry-all-errors --speed-limit 300000 --speed-time 30 `
      -H "User-Agent: $ua" -C - -o $dst $jobs[$k].url
  $sz = (Get-Item $dst).Length
  $dt = ((Get-Date) - $t0).TotalSeconds
  $rate = $sz / 1MB / [Math]::Max($dt, 1)
  Add-Content $log ("{0} END {1} {2}/{3} {4:N1}MB/s" -f (Get-Date -Format 'HH:mm:ss'), $k, $sz, $exp, $rate)
}
Add-Content $log ("{0} ALL DONE" -f (Get-Date -Format 'HH:mm:ss'))

ffmpeg -y -i "D:\BaiduNetdiskDownload\crossborder\data\videos\h3_video_00013_.mp4" ^
-vf "scale=1728:960:flags=lanczos,hqdn3d=6:4:8:6,unsharp=7:7:1.5:7:7:0.8,unsharp=3:3:0.8:3:3:0.4,split[orig][blur];[blur]gblur=sigma=1.5[blur];[orig][blur]blend=all_mode=normal:all_opacity=0.3,eq=contrast=1.08:saturation=1.05:brightness=0.02,curves=all='0/0.02 0.25/0.26 0.5/0.52 0.75/0.78 1/0.98'" ^
-c:v libx264 -crf 15 -preset veryslow -pix_fmt yuv420p ^
-c:a copy ^
"D:\BaiduNetdiskDownload\crossborder\data\videos\h3_video_00013_AGGRESSIVE.mp4"
# MEDIA-002 HEIF/HEVC 分发登记

原创接口、隔离转换工作进程、色彩事实生成器、合成样本和验收代码为项目原创增量，依照根 COPYRIGHT.md；不将第三方代码改授许可证。保留既有410份法律文本及其原索引，新增法律文本单独登记于 `heif-notice-index.json`，从核验过的官方源归档逐字复制。

|组件|实际选择|原许可与处理|
|---|---|---|
|pillow-heif|1.9.0，Linux从PyPI sdist编译|BSD-3-Clause，保留版权、许可和免责文本；对应sdist进入每次发行法律包|
|Pillow|13.0.0，满足包装器>=13要求|MIT-CMU及其内部第三方许可；仍执行实际 Pillow/FriBiDi 修改、重链接验证和对应源码收集|
|libheif|1.23.7，官方release源码SHA256固定|LGPL-3.0-or-later，动态库及原COPYING，保留完整对应源码、构建选项和可重建替换流程|
|libde265|1.1.3，官方release源码SHA256固定|库LGPL-3.0-or-later；保留库COPYING、AUTHORS及上游根GPL文本；不构建/分发GPL命令行解码工具|

来源 URL、版本和SHA256：`third_party/heif-sources.json`。`scripts/build_heif_native.py` 下载并验证源码，离线断开 CMake FetchContent，检查实际 CMakeCache，构建共享库；只启用 libde265 HEVC 解码，关闭x265/其他编码器、未压缩编解码、插件加载、其他解码器、CLI、测试和开发工具。基础镜像不切换、数据库镜像不打包。独立 SDK 位于 `/opt/heif`，动态加载路径 `/opt/heif/lib`；真实库SHA256、编译器、CMake和构建选项写入 `heif-build.json` 并随镜像提供。pillow-heif 不使用带 opaque codec .libs 的预构建Linux wheel。

对应源码收集从实际 Docker TAR 的库字节、构建记录和包元数据核对两个原生源归档和包装器sdist，不以某个开发机环境代替。原生库字节不同、源缺失、带未审核wheel库或替换验证缺失时禁止发行。`scripts/test_heif_relink.py` 在一次性容器中从精确归档分别修改两个库的版本返回值、重编译，用 `LD_LIBRARY_PATH` 加载替换库，验证实际包装器及图片解码/方向；不修改用户镜像。实现、合成fixture及源码包校验记录随应用对应源码分发。用户可用应用源码同一配方重建自己的兼容共享库，在隔离环境用 `/opt/heif/lib` 替换或设置自己的动态库路径；不限制为调试这些修改而进行的逆向工程。替换后应验证所有图片与备份恢复，不在生产数据上直接试验。

Windows CI 使用官方Windows wheel测试原生兼容性，不产生或发布Windows二进制包，其wheel中的编码器仅用于生成原始合成照片。CI宿主的Linux wheel同样仅作测试样本生成，不能代替最终业务镜像的源码构建解码器。不能将测试工具的额外编码器列为业务镜像已交付组件。

HEVC 的专利权与软件版权许可是不同事项；本记录不授予第三方专利权、不保证所有法域和使用模式均无需许可。分发范围保持个人自行部署软件，任何新商业/硬件集成发行需独立评估；不得以GPL/LGPL文本声称已获全部专利许可。未知上游变更或具体权利主张必须另行审查。

验收状态以当前HEAD实际CI为准。新增二进制义务在实际镜像构建、对应源码闭包和两个库的修改替换测试完成前不标记通过。

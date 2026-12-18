# Docker 管家（飞牛 fnOS 原生应用）

一个轻量的 fnOS 原生应用，用来查看 NAS 上的 Docker 容器、记录备注，并启动、停止或重启容器。应用自身不是 Docker 容器，使用 Python 标准库直接连接宿主机 Docker Engine Unix socket。

## 功能

- 查看容器名称、运行状态、镜像、创建时间和端口。
- 为容器保存用途备注；Compose 容器按 project/service 标签关联，普通容器按名称关联。
- 启动、停止和重启容器。
- 每 15 秒刷新状态，备注保存在 fnOS 持久数据目录。

## 权限与网络

管理 Docker Engine 的 Unix socket 等同于宿主机 Docker 管理权限。包声明以 root 启动，以读取 `/var/run/docker.sock` 并控制容器。Web 服务只绑定 `127.0.0.1:29879`，不监听 LAN 地址；桌面入口使用 fnOS 本地 URL 入口。请只给受信任的 fnOS 用户开放应用图标。

该应用不提供 Docker 创建、删除、镜像拉取、终端或文件系统浏览功能。

## 构建

需要飞牛 fnOS `fnpack` 1.2.4 或兼容版本，以及目标 x86_64 NAS：

```sh
fnpack build -d .
```

构建产物由 fnpack 放在当前目录。也可使用 `./build.sh` 在目标 NAS 上构建。安装后在应用中心手动安装 FPK，并从桌面打开“Docker 管家”。

## 备注关联说明

Compose 容器使用 Compose project/service 标签，容器重建时通常仍能找到原备注。未使用 Compose 的容器按名称关联；重命名后需要重新填写备注。备注数据存放于 `${TRIM_PKGVAR}/notes.json`。

# 巡展声音导览发行与离线听机

录音组交付编号声轨，声音编辑裁切两层原帧并试听，发行员冻结展次件。展厅听机安装完整件后可断开发行端，访客仍可在章间跳转或关闭口述。值班员将实际播出的回执交回核存，次班以闭听号查到原样值、顺序和出处。

## 运行

使用 Python 3.11 标准库。完整回归由物化时提供的 `check_project.py` 发现 `tests` 包下的测试。演示在临时目录运行三个真实 HTTP 服务并检查从登记到闭听的结果。

```text
python3 -B check_project.py
python3 -B demo.py
```

手工调用时，在项目目录的三个终端分别启动以下命令。各服务只监听本机。首次启动创建数据库，重复启动保留原修订、现稿、发行、听次和历史。核回端以只读方式访问另外两库，源端 HTTP 停止后仍可核对已经冻结的版本。

```text
python3 -B -m release.http --db source.db --port 8101
python3 -B -m listener.http --db listener.db --port 8102
python3 -B -m review.http --db review.db --source-db source.db --listener-db listener.db --port 8103
```

## JSON 接口

POST 接受 UTF-8 JSON，GET 接受 URL 编码查询参数。下表中的字段为必需字段。标识使用非空字符串，帧号使用从零开始的整数。成功返回 HTTP 200，错误正文为 `{"error":"错误码"}`。

| 服务 | 请求 | 字段和结果 |
| --- | --- | --- |
| 源端 | `POST /track` | `track, revision, kind, samples`。`kind` 为 `bed` 或 `narration`。返回带原帧号的不可变修订。 |
| 源端 | `GET /track` | `track, revision`。读取同一修订。 |
| 源端 | `POST /chapter` | `draft, chapters`。每项含 `chapter, bed, narration`。返回整份有效稿的 `draft, order, chapters`，其中章帧有两层样值及原出处。 |
| 源端 | `GET /chapter` | `draft`。读回现稿。 |
| 源端 | `GET /preview` | `draft, chapter`。返回 `frames` 中逐帧定音样值和各层出处。 |
| 源端 | `POST /publish` | `request, draft, order`。`order` 是现稿全部章节的显式排列。发行号等于发行请求号；返回 `edition, receipt, package`。 |
| 源端 | `GET /edition` | `edition`。读回指定版本的冻结 `package`。 |
| 听机 | `POST /install` | `package`。成功返回 `edition, order` 并切换供新听次使用的版本。 |
| 听机 | `POST /control` | `session, action`。`start` 开听，`select` 加 `chapter` 选章，`narration` 加布尔 `enabled` 切换口述。返回完整听次状态。 |
| 听机 | `GET /session` | `session`。返回绑定版本、章帧、格数、口述开关及下个序号。 |
| 听机 | `POST /play` | `session, request, chapter, frame`。返回 `session, request, chapter, frame, sequence, sample, origin`。 |
| 听机 | `GET /play_read` | `session, request`。查询已提交的原实播回执。 |
| 核回端 | `POST /closeout` | `closeout, session, plays`。`plays` 是按首次实播序提交的完整回执数组。返回 `closeout, session, edition, plays`。 |
| 核回端 | `GET /close_read` | `closeout`。读回原签存报告。 |

`sample.json` 给出可直接注册和编排的样例。取材项含 `track, revision, start, stop`，区间左闭右开。`narration` 可以整层为 `null`；口述声轨中也可用 `null` 表示某原帧缺席。值为零的口述有出处并参与压音。声轨非空，已指定的两层须等长。整份稿通过校验后才替换现稿。

发行包包含版本化格式、章序、每章覆盖、逐帧出处及可离线播放的正文。冻结件中的章内试听供核对签发时的内容。听机校验正文、清单和出处后才激活装载；旧听次继续使用原绑定版，重复安装同正文可重新启用该版。同一轨修订、发行请求、听次内的播放请求和闭听号均按原有身份校验，合法复领保留原结果。开听需要一个新听次号。

## 播放和核回

样值是有符号八位整数。每次定音试听按章从四格起步，每个新听次也从四格、口述开启起步。每次首次出声时，存在并启用口述则先减一格，其余情况先加一格，上下限为一格和四格。底乐乘然后继格数并除以四，向零取整，再加入已启用的口述，最后限幅。底乐为 100、口述为 70 的三次实播依次为 127、120、95；之后关闭口述，底乐 100 的首帧为 50。`origin` 的口述项标识冻结的源出处，即使这一帧的口述在听次中已关闭。

选章会把读头移到目标章首帧。章尾读头需要选章才能继续。跳章、切换口述、查单和复领保留音量与实播序。新播放同时核对预期章与帧，事务提交样值、出处、下一读头、格数和原回执。失答后可同库重开并按原号复领；同号换章或换帧会被拒绝。首次实播序从 1 开始。

闭听使用提交时的一份可信实播快照，接受空序列，报告只包含已经实际播过的项目。项目顺序、请求身份、样值和听次固定版本的出处须一致。闭听签存固定该次快照，后续签发或实播不会改写已存报告。

非法格式、轨种、样值、区间或出件正文返回 400。未知修订、稿、章、听次、版本或回执返回 404。身份异参、过期读头、章尾、无装载版及交班冲突返回 409。拒绝的稿更新、装载、播放和闭听均保留既有有效状态。回归覆盖两层对齐与截断、旧发行复读、缺帧和错出处拒收、断源跳章、失答重开、以及实际顺序与版号的闭听核验。

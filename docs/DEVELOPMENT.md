# 开发指南

本指南对应 2.2 源码，面向准备修改选牌规则、增加模板或排查漏识别的开发者。使用方法和灵感来源见 [README](../README.md)。

## 1. 在本地跑通测试

使用 Windows x64、Python 3.12（含 Tkinter）。程序在导入时会使用 Win32 接口，测试也需要 Windows。以下命令在仓库根目录的 PowerShell 中运行。

~~~powershell
python -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
& $python -m unittest -v test_engine test_shop
& $python app.py
~~~

先在模拟输入上测试。test_engine.Fake 记录点击位置，可以通过替换 snap、wait 和 click 控制画面和时间，无需打开游戏。不要让单元测试调用真实鼠标。

## 2. 模块分工

| 文件 | 主要入口 | 责任 |
| --- | --- | --- |
| [app.py](../app.py) | App.engine、App.worker、Viewer | 装载启用名单、构建引擎、在工作线程运行任务，通过队列更新界面，保存本局记录 |
| [engine.py](../engine.py) | Engine.run、RoundActions、Desktop | 调度商店和奖励，核对多帧状态，执行点击或拖放 |
| [shop.py](../shop.py) | free_cards、reward_choice、idle_elites、coins | 识别奖励、精锐、整备格和金币道具。函数只处理画面，不操作鼠标 |
| [vision.py](../vision.py) | decode、gray、match、resize | 校验图片，转换灰度，缩放和匹配模板 |
| [wallet.py](../wallet.py) | wallet_rect、read_gold | 截取余额区域，用 digits.png 中的字形读数。读不清返回 None |
| [privilege.py](../privilege.py) | elevated | 查询进程权限，辅助诊断鼠标移动失败 |

### 坐标和模板

Desktop 使用游戏客户区像素，点击前计算屏幕坐标。RoundActions.screen 将客户区缩放为 1277 × 718 的 BGR 图像。shop.SLOTS 从左到右记录 10 个整备格中心，shop.REWARDS 记录三张免费卡的中心。内部索引从 0 开始，界面保护格从 1 开始，空格照数。下发操作前用 RoundActions.point 转回客户区。

普通商店的模板在 Engine 初始化时按截图来源宽度缩放，匹配画面宽度最多为 766 像素。免费奖励使用另一套坐标，所以 target_reward 在 1277 / 766 附近试三个缩放比例。较完整的卡片会另验上半部头像，以减轻价格变化和下半部金光的影响。个人卡片在“设置”目录中，逻各斯示例在 logos.png，固定的界面特征由 shop.atlas 从 shop.npz 读取。

## 3. 三连如何选牌

1. Engine.run 看到免费奖励时优先交给 RoundActions.reward。free_cards 检查左侧暗区和至少两个青色零价标记，避免把普通商店认成奖励。
2. App.engine 已排除禁用项。reward_choice 先把全部启用模板传给 target_reward，不经过普通商店的 Engine.candidates，也不读取两次上限。缪尔赛思及别名在 MUEL_NAMES 中单独处理。命中多个目标时取匹配分最高的一张。
3. 没命中目标才查询 history。priority_reward 先找缪尔赛思，再找带 VI 标记和金光的其他卡。没有候选时取第一张未达上限的杂牌，全满时暂停。
4. 返回值是 (匹配分, 名称或类型, 卡位索引)。普通目标保留，MUEL 和 None 需要核对唯一新增格后出售，OWNED 表示要保留并计数的其他发光六星。卡位为 None 时禁止点击。
5. 点击前复核选牌结果和整备区占位。点击后若两帧都确认已换成下一排免费卡，返回主循环继续识别。只有 OWNED 会更新次数。已启用的目标即便先前作为非目标拿过两次，也继续选取。
6. reward_signature 用头像和名字组成 40 × 40 的灰度特征。reward_key 允许同一干员换列，App.engine 把计数保存到“设置/本局六星.json”。记录是从助手观察到的画面推断的，无法知道启动前所有手动选牌。新对局需手动清零。

只改优先顺序时，先修改 shop.reward_choice，再检查 RoundActions._reward 的计数、出售和连续触发分支。不要将卡位索引当成干员身份。

## 4. 满员时购买第三张

这条规则在普通商店双击购买之前执行。它与免费三选一、低于 2 金时的补金流程分别处理。

1. 自动模式开启 make_room 且十个整备格均有等级标记时，常规精锐清理延后。RoundActions.make_room 遍历符合余额规则的所有启用目标，避免其他卡片匹配分更高而挡住第三张。
2. shop.ordinary_pair 根据 PAIR_SPRITES 中的形象和等级标记查找普通副本，排除识别到的精锐。整备区使用非负格号，战场只参与识别，用负值表示位置，不参与出售。场上遮挡、动作和缩放可能导致漏识别。
3. wallet.shop_price 在标准 16:9 商店的六个价格位置读取 1 到 4 金的数字。保守地按卖一人至少返 1 金估算。无法识别价格或预计仍不够时不卖。部分截图和自定义卡片可能无法匹配。
4. TripleOffer 保存名称、卡位坐标、对子和价格。verify_offer 在选人前、点开详情前和购买前重新核对。出售沿用 sale 的保护格、详情和按钮检查，并排除组成对子的两人。每次腾位只允许完成一笔出售。
5. 只有确认原格变空、金币到账、第三张与对子未变才允许购买。买后等待免费三连弹窗，超时暂停，避免再次卖人。若游戏版本改变了弹窗或价格的位置，应先用模拟画面验证。

## 5. 增加识别规则

- **增加普通目标** 可以直接在界面截图并启用。卡片名字用于低余额规则和精锐识别，需与代码中的干员名一致。仅添加商店卡片不会自动获得精锐出售能力。
- **增加精锐目标** 先在 shop.py 实现精锐判定，用同名普通卡、相邻发光卡和空格作反例。接入 idle_elites、RoundActions.sale 及需要的补金分支。详情名、对应位置和精锐状态必须一致。不要只凭金光卖卡。
- **调整界面位置** 在标准尺寸的画面上测量，先验证 16:9 缩放和最右格，再验证被遮挡、弹窗和空位场景。新增固定模板时保持灰度数组格式，使用 allow_pickle=False 加载，不把完整游戏截图或个人目录提交到仓库。
- **鼠标安全** 保留 Desktop.guard 对前台、停止信号、窗口尺寸的检查。拖动失败也要释放鼠标。出售一律经由 RoundActions.sale 再核对保护格，余额未知不可当作 0 金处理。

## 6. 回归清单与发布

只运行本版的两项关键回归测试可用以下命令。

~~~powershell
& $python -m unittest -v test_shop.Multiple.test_enabled_target_beats_muel_even_after_two_glowing_picks test_shop.Multiple.test_target_starts_next_reward_without_counting_or_selling
~~~

| 场景 | 预期 |
| --- | --- |
| 已有两次历史的发光逻各斯与缪尔赛思同时出现 | 选已启用的逻各斯，不写入次数，不走杂牌出售 |
| 领取目标立刻弹出下一组三连 | 不重复点击旧位置，回主循环重新选 |
| 禁用目标、缪尔赛思和其他发光卡同现 | 先领缪尔赛思，只有确认新增格且未锁定才出售 |
| 余额 5 金和 6 金 | 开启低余额规则时，前者只考虑指定三名，后者检查全部普通目标，免费三连不受影响 |
| 保护格、错误详情、余额读取失败 | 不对未确认的干员执行出售 |
| 满员但只有一张普通卡和一张同名金卡 | 不作为对子，不为该卡出售 |
| 满员、第三张售价 4 金、余额 3 金 | 排除保护格和组成对子的两人，只腾一格，到账后核对再买 |
| 腾位后第三张移动、消失或买后未触发三连 | 暂停，不再腾第二格 |

提交前运行完整测试。发布时从干净的工作目录执行下列命令。

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\build.ps1
Get-FileHash .\dist\WeishuAssistant.exe -Algorithm SHA256
~~~

将公开版程序单独复制到空目录，验证首次启动和退出，检查包中只有公开模板，没有 personal、设置、日志和个人卡库。发布说明记录版本、测试范围、已知限制和文件摘要。只上传公开版。对局录屏、完整截图和本局识别特征都应留在本机。

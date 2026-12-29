# StickS3 の Renode 試験

[board.json](board.json) で SoC、表示位置、音声デバイスと起動設定を選び、[sticks3.repl](sticks3.repl) でフラッシュと PSRAM を接続します。ボタンや液晶の GPIO は [基板プロファイル](../../profiles/arduino-esp32.json) に定義します。[Renode のモデル](../../../tools/simulation/renode/README.md) と [TCP Bridge](../../../tools/simulation/README.md) は tools で共有します。

確認したい内容に応じて、周辺回路の単体試験と、配布イメージからの起動試験を独立に実行できます。実機の書き換えや通信は行いません。

Windows で WebPanel を使う場合は [WSLC 版 Renode の準備](../../../../BUILD.md#wslc-版-renode-の準備) に従います。既定は WSLC の Linux ARM64 版です。Windows x64 版は同じ文書の切り替え手順で選べます。各環境で対応する tlib を使用してください。

## 必要なもの

- [Renode 1.17.1](https://github.com/renode/renode/releases/tag/v1.17.1) と Python 3.10 以上。以下は Product 直下での実行例です。Renode が PATH にない場合は `--renode` で実行ファイルの絶対パスを渡します。
- 単体試験のビルドには、[Board プロファイル](../../profiles/arduino-esp32.json) で使う PlatformIO の Arduino-ESP32 SDK と `xtensa-esp32s3-elf-gcc` が必要です。試験では espressif32 6.12.0 と GCC 8.4.0 を使用しました。
- 起動試験には [Espressif の ESP32-S3 revision 0 ROM](https://github.com/espressif/qemu/blob/esp-develop/pc-bios/esp32s3_rev0_rom.bin) と、8 MiB 構成の配布物が必要です。使用した ROM の SHA-256 は `b5c7090cc22efce51c1323cef31ca96fcd673a5b1d1b1017e219d393f2659913` です。ROM は同梱しません。

## 1. 最小 ELF、UART、ボタン、SPI2、LCD

```sh
# PIO_PACKAGES は PlatformIO の packages ディレクトリ
export PATH="$PIO_PACKAGES/toolchain-xtensa-esp32s3/bin:$PATH"
python3 repos/board/simulation/renode/check.py \
  --sdk "$PIO_PACKAGES/framework-arduinoespressif32/tools/sdk/esp32s3"
```

`uart.S` は UART0 に `S3` と改行を送ります。`buttons.c` は SDK の低レベル関数とレジスタ定義を使う独立したテストです。FreeRTOS を起動しません。モニターから GPIO11・12 の入力レベルを切り替え、CPU が読み取った値、GPIO38 の出力、SPI2 の D/C と全バイト列、ST7789 の表示用バッファを照合します。LCD 上の試験位置はコントローラ座標 (52, 40) と (53, 40) です。

| ボタン | UART | BL | RGB565 の 2 画素 |
| --- | --- | --- | --- |
| なし | 0 | 0 | 0000 0000 |
| A | 1 | 1 | f800 0000 |
| B | 2 | 1 | 0000 001f |
| A と B | 3 | 1 | f800 001f |
| なし | 0 | 0 | 0000 0000 |

`--sdk` を `--probes <前回の出力ディレクトリ>` に替えると、コンパイラがない Windows でも同じ `probe.elf` と `exercise.elf` を再実行できます。

## 2. 配布用 BIN から起動

以下はホスト上で `check.py` を直接実行する例です。Linux ARM64 では下の「製品用モデルの準備」を済ませ、`ESP32S3_ROM` に ROM の絶対パスを設定します。Windows で直接実行する場合は Windows x64 版を準備し、対応する実行ファイルと ROM を指定します。

```sh
python3 repos/board/simulation/renode/check.py \
  --images .pio/build/product --rom "$ESP32S3_ROM" --elf ".pio/build/product/firmware.elf" --renode "$RENODE"
```

`bootloader.bin`、`partitions.bin`、`boot_app0.bin`、`firmware.bin` を仮想フラッシュの 0、0x8000、0xe000、0x10000 に配置します。入力は新しい試験ディレクトリへコピーします。SHA256SUMS があれば全 4 ファイルを照合します。ROM のリセットベクタから実行し、起動先を観測します。実行中の命令の置換や関数のスキップは行いません。

`--elf <同時に生成した firmware.elf>` を指定すると、BIN 内の ELF ダイジェストと一致した場合だけ同梱の `firmware.nm` か `xtensa-esp32s3-elf-nm` で関数位置を読みます。ELF はシンボル照合用です。省略時はブートローダーとアプリのエントリまでを観測でき、Arduino 起動成功とは判定しません。

出力先は毎回新規作成します。`--output` で親ディレクトリを指定できます。`*.resc` はこの試験用の Renode コマンド、`*.log` は実行ログ、`*.uart` は UART0 出力です。ROM や配布物のコピーを含むため、出力先を Git に追加しないでください。

| 終了コード | 意味 |
| --- | --- |
| 0 | 指定した試験を通過。単体試験のみの場合、製品起動は判定しない |
| 1 | 入力の不整合、試験環境の異常、期待値との不一致など |
| 2 | ブートローダーに到達したが、アプリの `app_main`、`setup`、`loop` までを確認できない |

## 製品用モデルの準備（Linux ARM64）

実機用 BIN の経路には [ESP32-S3 と浮動小数点の修正](../../../tools/simulation/renode/soc/esp32s3/tlib-esp32s3.patch) と [S32C1I の修正](../../../tools/simulation/renode/soc/esp32s3/tlib-xtensa-s32c1i.patch) の両方を適用します。Renode 1.17.1 の Linux ARM64 portable 版を展開し、別の検証用コピーを用意してください。以下は [renode-infrastructure](https://github.com/renode/renode-infrastructure/tree/137582ff0564c25f0bf3ea24870018c87a66f88c) の同じリビジョンをサブモジュール込みで取得し、コピー側だけを更新する手順です。CMake、Ninja、C コンパイラー、Git を使います。

```sh
# Product 直下。RENODE_DIST は未変更の展開先（renode 実行ファイルがあるディレクトリ）。
lab=$(mktemp -d)
git clone https://github.com/renode/renode-infrastructure.git "$lab/infra"
git -C "$lab/infra" checkout 137582ff0564c25f0bf3ea24870018c87a66f88c
git -C "$lab/infra" submodule update --init --recursive src/Emulator/Cores/tlib
cores="$lab/infra/src/Emulator/Cores"
git -C "$cores/tlib" rev-parse HEAD  # c04522a9c886ba743c77a86b0c879103a2ef46d0
soc="$PWD/repos/tools/simulation/renode/soc/esp32s3"
git -C "$cores/tlib" apply "$soc/tlib-esp32s3.patch" "$soc/tlib-xtensa-s32c1i.patch"
cmake -S "$cores" -B "$lab/build" -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DHOST_ARCH=aarch64 -DTARGET_ARCH=xtensa -DTARGET_WORDS_BIGENDIAN=OFF
cmake --build "$lab/build" --parallel 6
cp -a "$RENODE_DIST" "$lab/renode"
cp "$lab/build/tlib/translate-xtensa-le.so" "$lab/renode/platform-lib/linux-arm64/"
export RENODE="$lab/renode/renode"
python3 "$soc/check_msub.py" --renode "$RENODE"
python3 "$soc/check_s32c1i.py" --renode "$RENODE"
```

Git の改行変換が無効な Linux 上の LF のソースを使用します。1 つ目のパッチは [ERI デバッグ制御 #79](https://github.com/antmicro/tlib/pull/79)、[ESP32-S3 の浮動小数点命令 #80](https://github.com/antmicro/tlib/pull/80)、[非整列アクセス #81](https://github.com/antmicro/tlib/pull/81) の修正と、以下の SoftFloat の変更をまとめたものです。個別の PR を重ねて適用する必要はありません。2 つ目のパッチは S32C1I の比較失敗時に書き込みが発生する問題を修正します。両方の命令試験が通ったことを確認してください。

## 3. Koyori の WebPanel

Linux ARM64 で直接起動する場合は、上記の `RENODE` と `ESP32S3_ROM` を設定したまま、Product 直下で `python3 simulate.py start` を実行し、[WebPanel](http://127.0.0.1:8836/) を開きます。`python3 simulate.py test` でボタンと文字入力からの音声を検査します。終了は `python3 simulate.py stop` です。詳しくは [Product のビルドと検証](../../../../BUILD.md) を参照してください。

## モデルの範囲

- `esp32s3.repl` の単体用 SPI2 と、実機用 BIN が使う `boot.repl` の SPI3 を区別します。製品の画素は SPI3 の FIFO・送信 DMA を観測し、`st7789.py` が縦画面の RGB565 として復元します。パネルの回転、読出し、全コマンドには対応していません。
- フラッシュは毎回新しい仮想メモリに置き、変更を配布物に書き戻しません。MMU は 64 KiB ページをコピーし、PSRAM データのマッピング解除時に内容を退避します。複数のキャッシュ窓の同時更新や電気的なタイミングは再現しません。
- 第 2 コアの起動、割り込み、タイマー、GPIO、M5PM1 の一部、バックライトの PWM をモデル化しています。共通モデルは USB シリアルの EP1、ES8311 のレジスタ、I2S0 の送信 DMA と EOF 割り込みを追加し、送信 PCM を観測しています。Koyori は 24 kHz ステレオ 16 bit を指定します。USB 列挙、アナログ段、無線、実際の電池は対象外です。
- WebPanel は同一 PC 内の試験用です。入力はボタンを離した時点で押下時間を仮想時間の 120～2000 ms に収めて順次再生します。同時押しや厳密なタイミングの検証には使えません。

## MSUB.S の符号を確認する

Koyori の浮動小数点 FFT では、複素数の積を計算するときに MSUB.S を使います。例えば 2 − 3 × 4 の正しい結果は −10 です。従来のライブラリでは +10 になり、音声に高周波ノイズが混ざりました。

tlib c04522a の softfloat-2/softfloat-2.c は乗算と加算の符号指定をビットごとに検査します。softfloat-2.h の float_muladd_negate_result が 3 だったため、積だけを反転する 2 と加数だけを反転する 1 のどちらでも、結果全体の反転が有効になっていました。4 は半分にする操作で使用済みです。このパッチでは結果の反転に独立した 8 を割り当てます。変更は SoftFloat 共通部にありますが、今回ビルドして確認したのは Xtensa 用ライブラリです。

check_msub.py は ROM やコンパイラを必要としません。ESP32-S3 の仮想 CPU と RAM だけを作り、MSUB.S、MADD.S、MSUB.S の順に計算し、結果を整数レジスタに取り出します。合格値は −10、14、−2 です。旧版は 10、14、2 でした。上のビルド手順では、旧パッチを適用済みのツリーに重ねず、記載のリビジョンから開始します。

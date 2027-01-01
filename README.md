# evv-board-m5sticks3

M5Stack StickS3 (K150) の独立した基板定義とArduino USB/LCDアダプター。
基板は端子・LCD・電源・物理ボタンを所有し、アプリの質問やセッションを解釈しません。

- 135×240 ST7789P3、非タッチ、A(GPIO11)・B(GPIO12)の2ボタン。
- M5Unifiedの内蔵マイクを明示的に開始・停止し、pollのaudio callbackで16kHz/mono/PCM16を提供します。アプリの録音・音声認識・回答は所有しません。録音用PSRAM領域はaudioBufferで確保します。
- 側面リセットは通常入力として扱いません。Plus2のGPIO4電源保持は使用しません。
- 電源管理はM5PM1。無線の実装先は今後の独立したBLE通信部品です。
- 現段階のアダプターはUSBのみ。BLE・SPP・Wi-Fiの実装は含みません。
- 公式資料から定義しています。2026-11-01にStickS3 Productでファームウェアのビルド成功を確認しました。書き込み・実機の電源制御は未検証です。

出典: https://docs.m5stack.com/en/core/StickS3

## ピン配置（公式資料）

- [M5Stack StickS3 PinMap](https://docs.m5stack.com/en/core/StickS3#pinmap)
- [公式ピン配置図（SVG）](https://m5stack-doc.oss-cn-shenzhen.aliyuncs.com/1145/pinmap_hat2_host_v2.svg)

## PC での試験

[StickS3 のバイナリ透過シミュレーション](simulation/renode/README.md)では、パッチ適用版 Renode とこのボードモデルで VibeRemote の実機用 BIN を無変更で起動しました。WebPanel で A・B 操作と SPI3 の液晶出力を確認済みです。専用 ELF による GPIO・SPI2・LCD の単体試験も別に実行できます。

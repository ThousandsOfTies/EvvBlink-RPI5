# EvvBlink-RPI5

Raspberry Pi 5 用の Embedded Workbench Product。既存の EvvBlink と同じ
`evv-app-blink` を App として固定し、Pi 5 の基板・OS・GPIO 対応は Board が持ちます。
Product が持つのは配線 CSV、Linux の起動口、WebPanel の接続です。

| 役割 | この Product で使う場所 |
| --- | --- |
| 点滅、デバウンス、長押しの扱い | `sources/app` |
| Raspberry Pi OS ARM64、RP1 の GPIO・物理ピン対応 | `sources/board` |
| Web Bridge と共通ブラウザー部品 | `sources/tools` |
| ボタンとLEDの結線、起動、パネルの割当 | `hardware/connections.csv`、`src/main.cpp`、`panel/` |

## WSLでビルドして検証する

Embedded Workbench、Python 3.11 以上、AArch64 GNU C++、aiohttp、`gpio-sim` が
有効な Linux を用意します。Product のルートで実行します。

```sh
git submodule update --init --recursive
evv product validate
evv product build
evv product build --for simulation
```

ターゲット用の `.evv/blink` は静的リンクの AArch64 ELF です。
simulation build はこのファイルのハッシュを照合します。シミュレーターは同じ ELF を
仮想 GPIO チップへ接続します。WSL 内で `evv` が利用できる root 環境から
`evv product sim start` を実行し、[WebPanel](http://127.0.0.1:8791/) を開きます。

```sh
evv product sim status
evv product sim test
evv product sim stop
```

LED は 500 ms ごとに反転し、押すたびに 125 ms と 500 ms が切り替わります。
自動試験は WebPanel と同じ Bridge を通じて押下・解放を送り、LED信号を観測します。

## Pi 5 で確認する

ボタンは物理ピン 11（GPIO17）と GND の間につなぎます。LED は物理ピン 12
（GPIO18）から 330 Ω を直列に入れてアノードへ、カソードを GND へ接続します。
`.evv/blink` と `.evv/SHA256SUMS` を実機の同じディレクトリに転送して実行します。

```sh
sha256sum -c SHA256SUMS
./blink
```

プロファイルの既定は RP1 が `/dev/gpiochip0` の構成です。RP1 が別番号のOSでは、
`gpiodetect` で `pinctrl-rp1` の番号を確認し、`./blink --gpiochip /dev/gpiochipN` を使えます。
WSLでの結果に加えて、Pi 5 でハッシュ・押下・LEDの切り替えを確認してください。

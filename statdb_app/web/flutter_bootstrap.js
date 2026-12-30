{{flutter_js}}
{{flutter_build_config}}

// BIZ UDPゴシックに無い文字 (絵文字など) を、Google のフォントへ取りに行かせない
// (DESIGN.md K9)。"data:," なら通信そのものが起きず、その文字は □ になる。
// 無いフォルダーを指すと、失敗するたびに際限なくやり直すので使わない。
_flutter.loader.load({
  config: { fontFallbackBaseUrl: "data:," },
});

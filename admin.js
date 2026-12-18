"use strict";
const mapDisplay = window.ParkingMapDisplay;

/* =========================================================
   【このファイルの役割】
   管理者が駐車場レイアウトを作成・編集するための画面制御を担当する。

   主な責務：
   1. facilityId 単位でレイアウトを作成・切替
   2. 駐車区画・道路・建物・各種設備の追加／移動／編集
   3. 白紙キャンバス上で敷地・建物・道路を多角形として自由作図
   4. localStorage への端末内保存
   5. Supabase設定時は編集内容をクラウドへ自動反映
   6. JSON・parking-layouts.js の入出力によるバックアップ

   座標 x / y は画面表示用CSS座標ではなく、各施設のキャンバス上の
   論理座標として保存する。ユーザーアプリはこの座標を百分率へ変換して表示する。
   ========================================================= */

/* =========================================================
   駐車場マップ管理：状態と定義
   ========================================================= */

/* オブジェクト追加時の初期寸法と名称。寸法はキャンバス上の論理ピクセル。 */
const LEGACY_OBJECT_DEFAULTS = Object.freeze({
  parkingSpace: { width: 70, height: 130 },
  road: { width: 260, height: 90 },
  sidewalk: { width: 260, height: 45 },
  crosswalk: { width: 110, height: 45 },
  building: { width: 260, height: 160 },
  buildingEntrance: { width: 34, height: 34 },
  parkingEntrance: { width: 42, height: 42 },
  stopLine: { width: 110, height: 14 },
  speedBump: { width: 110, height: 22 },
  noEntry: { width: 42, height: 42 },
  cartCorral: { width: 120, height: 80 },
  bicycleParking: { width: 150, height: 80 },
  motorcycleParking: { width: 110, height: 80 },
  loadingZone: { width: 180, height: 100 },
  evCharger: { width: 42, height: 42 },
});

const OBJECT_DEFAULTS_VERSION = 11;
const CANVAS_SIZE_VERSION = 2;
const DEFAULT_CANVAS_WIDTH = 1800;
const DEFAULT_CANVAS_HEIGHT = 1200;

/* 航空写真上で白線へ合わせやすいよう、従来の約1/2を初期寸法にする。 */
const V2_OBJECT_DEFAULTS = Object.freeze({
  parkingSpace: { width: 32, height: 58 },
  road: { width: 130, height: 44 },
  sidewalk: { width: 130, height: 22 },
  crosswalk: { width: 54, height: 22 },
  building: { width: 140, height: 90 },
  buildingEntrance: { width: 20, height: 20 },
  parkingEntrance: { width: 24, height: 24 },
  stopLine: { width: 54, height: 8 },
  speedBump: { width: 54, height: 10 },
  noEntry: { width: 24, height: 24 },
  cartCorral: { width: 60, height: 40 },
  bicycleParking: { width: 74, height: 40 },
  motorcycleParking: { width: 54, height: 40 },
  loadingZone: { width: 90, height: 50 },
  evCharger: { width: 22, height: 22 },
});

const V3_OBJECT_DEFAULTS = Object.freeze({
  parkingSpace: { width: 6, height: 12 },
  road: { width: 64, height: 18 },
  sidewalk: { width: 64, height: 8 },
  crosswalk: { width: 24, height: 10 },
  building: { width: 70, height: 44 },
  buildingEntrance: { width: 10, height: 10 },
  parkingEntrance: { width: 12, height: 12 },
  stopLine: { width: 24, height: 4 },
  speedBump: { width: 24, height: 5 },
  noEntry: { width: 12, height: 12 },
  cartCorral: { width: 28, height: 18 },
  bicycleParking: { width: 34, height: 18 },
  motorcycleParking: { width: 26, height: 18 },
  loadingZone: { width: 44, height: 24 },
  evCharger: { width: 10, height: 10 },
});

const V4_OBJECT_DEFAULTS = Object.freeze({
  parkingLot: { width: 620, height: 440 },
  nationalRoad: { width: 760, height: 90 },
  prefecturalRoad: { width: 680, height: 74 },
  publicRoad: { width: 560, height: 60 },
  parkingSpace: { width: 25, height: 50 },
  road: { width: 280, height: 58 },
  sidewalk: { width: 240, height: 24 },
  crosswalk: { width: 86, height: 32 },
  building: { width: 240, height: 150 },
  buildingEntrance: { width: 22, height: 22 },
  parkingEntrance: { width: 26, height: 26 },
  stopLine: { width: 86, height: 8 },
  speedBump: { width: 86, height: 12 },
  noEntry: { width: 26, height: 26 },
  cartCorral: { width: 72, height: 44 },
  bicycleParking: { width: 110, height: 48 },
  motorcycleParking: { width: 84, height: 48 },
  loadingZone: { width: 150, height: 78 },
  evCharger: { width: 22, height: 22 },
});

/* version 5で使っていた初期寸法。未調整の既存オブジェクトだけversion 6へ安全に移行する。 */
const V5_OBJECT_DEFAULTS = Object.freeze({
  parkingLot: { width: 520, height: 360 },
  excludedParkingLot: { width: 300, height: 200 },
  nationalRoad: { width: 760, height: 90 },
  prefecturalRoad: { width: 680, height: 74 },
  publicRoad: { width: 560, height: 60 },
  parkingSpace: { width: 25, height: 50 },
  road: { width: 280, height: 58 },
  sidewalk: { width: 240, height: 24 },
  crosswalk: { width: 86, height: 32 },
  building: { width: 240, height: 150 },
  buildingEntrance: { width: 22, height: 22 },
  parkingEntrance: { width: 26, height: 26 },
  stopLine: { width: 86, height: 8 },
  speedBump: { width: 86, height: 12 },
  noEntry: { width: 26, height: 26 },
  cartCorral: { width: 72, height: 44 },
  bicycleParking: { width: 110, height: 48 },
  motorcycleParking: { width: 84, height: 48 },
  loadingZone: { width: 150, height: 78 },
  evCharger: { width: 22, height: 22 },
  roadSign: { width: 48, height: 58 },
});

/* version 6で使っていた小型初期寸法。未調整のものだけversion 7へ縮小する。 */
const V6_OBJECT_DEFAULTS = Object.freeze({
  parkingLot: { width: 420, height: 300 },
  excludedParkingLot: { width: 240, height: 160 },
  nationalRoad: { width: 600, height: 72 },
  prefecturalRoad: { width: 540, height: 60 },
  publicRoad: { width: 440, height: 48 },
  parkingSpace: { width: 20, height: 40 },
  road: { width: 220, height: 46 },
  sidewalk: { width: 190, height: 18 },
  crosswalk: { width: 64, height: 24 },
  building: { width: 200, height: 120 },
  buildingEntrance: { width: 16, height: 16 },
  parkingEntrance: { width: 18, height: 18 },
  stopLine: { width: 64, height: 6 },
  speedBump: { width: 64, height: 9 },
  noEntry: { width: 18, height: 18 },
  cartCorral: { width: 54, height: 32 },
  bicycleParking: { width: 84, height: 36 },
  motorcycleParking: { width: 64, height: 36 },
  loadingZone: { width: 112, height: 58 },
  evCharger: { width: 16, height: 16 },
  roadSign: { width: 34, height: 42 },
});

/* version 7で使っていた初期寸法。未調整の駐車枠だけversion 8へ縮小する。 */
const V7_OBJECT_DEFAULTS = Object.freeze({
  parkingLot: { width: 180, height: 120 },
  excludedParkingLot: { width: 100, height: 70 },
  nationalRoad: { width: 240, height: 30 },
  prefecturalRoad: { width: 220, height: 26 },
  publicRoad: { width: 180, height: 22 },
  parkingSpace: { width: 10, height: 20 },
  road: { width: 90, height: 20 },
  sidewalk: { width: 75, height: 8 },
  crosswalk: { width: 28, height: 10 },
  building: { width: 90, height: 55 },
  buildingEntrance: { width: 8, height: 8 },
  parkingEntrance: { width: 9, height: 9 },
  stopLine: { width: 28, height: 3 },
  speedBump: { width: 28, height: 4 },
  noEntry: { width: 9, height: 9 },
  cartCorral: { width: 24, height: 14 },
  bicycleParking: { width: 34, height: 16 },
  motorcycleParking: { width: 28, height: 16 },
  loadingZone: { width: 48, height: 24 },
  evCharger: { width: 8, height: 8 },
  roadSign: { width: 16, height: 20 },
});

/* version 8で使っていた初期寸法。未調整の8×16駐車枠だけversion 9へ縮小する。 */
const V8_OBJECT_DEFAULTS = Object.freeze({
  parkingLot: { width: 180, height: 120 },
  excludedParkingLot: { width: 100, height: 70 },
  nationalRoad: { width: 240, height: 30 },
  prefecturalRoad: { width: 220, height: 26 },
  publicRoad: { width: 180, height: 22 },
  parkingSpace: { width: 8, height: 16 },
  road: { width: 90, height: 20 },
  sidewalk: { width: 75, height: 8 },
  crosswalk: { width: 28, height: 10 },
  building: { width: 90, height: 55 },
  buildingEntrance: { width: 8, height: 8 },
  parkingEntrance: { width: 9, height: 9 },
  stopLine: { width: 28, height: 3 },
  speedBump: { width: 28, height: 4 },
  noEntry: { width: 9, height: 9 },
  cartCorral: { width: 24, height: 14 },
  bicycleParking: { width: 34, height: 16 },
  motorcycleParking: { width: 28, height: 16 },
  loadingZone: { width: 48, height: 24 },
  evCharger: { width: 8, height: 8 },
  roadSign: { width: 16, height: 20 },
});

/* version 9で使っていた初期寸法。version 10では線描画方式だけを更新する。 */
const V9_OBJECT_DEFAULTS = Object.freeze({
  parkingLot: { width: 180, height: 120 },
  excludedParkingLot: { width: 100, height: 70 },
  nationalRoad: { width: 240, height: 30 },
  prefecturalRoad: { width: 220, height: 26 },
  publicRoad: { width: 180, height: 22 },
  parkingSpace: { width: 6, height: 12 },
  road: { width: 90, height: 20 },
  sidewalk: { width: 75, height: 8 },
  crosswalk: { width: 28, height: 10 },
  building: { width: 90, height: 55 },
  buildingEntrance: { width: 8, height: 8 },
  parkingEntrance: { width: 9, height: 9 },
  stopLine: { width: 28, height: 3 },
  speedBump: { width: 28, height: 4 },
  noEntry: { width: 9, height: 9 },
  cartCorral: { width: 24, height: 14 },
  bicycleParking: { width: 34, height: 16 },
  motorcycleParking: { width: 28, height: 16 },
  loadingZone: { width: 48, height: 24 },
  evCharger: { width: 8, height: 8 },
  roadSign: { width: 16, height: 20 },
});

/* version 10で使っていた初期寸法。標識・停止線系だけversion 11へ小型化する。 */
const V10_OBJECT_DEFAULTS = Object.freeze({
  parkingLot: { width: 180, height: 120 },
  excludedParkingLot: { width: 100, height: 70 },
  nationalRoad: { width: 240, height: 30 },
  prefecturalRoad: { width: 220, height: 26 },
  publicRoad: { width: 180, height: 22 },
  parkingSpace: { width: 6, height: 12 },
  road: { width: 90, height: 20 },
  sidewalk: { width: 75, height: 8 },
  crosswalk: { width: 28, height: 10 },
  building: { width: 90, height: 55 },
  buildingEntrance: { width: 8, height: 8 },
  parkingEntrance: { width: 9, height: 9 },
  stopLine: { width: 28, height: 3 },
  speedBump: { width: 28, height: 4 },
  noEntry: { width: 9, height: 9 },
  cartCorral: { width: 24, height: 14 },
  bicycleParking: { width: 34, height: 16 },
  motorcycleParking: { width: 28, height: 16 },
  loadingZone: { width: 48, height: 24 },
  evCharger: { width: 8, height: 8 },
  roadSign: { width: 16, height: 20 },
});

/*
 * 白紙の模式図では 1m = 10px（0.1m/px）を基本縮尺とする。
 * 駐車ますの初期寸法は国土交通省資料を参考にし、普通車は一般的な
 * 2.5m×5.0mを研究用標準値として扱う。
 */
const SCHEMATIC_METERS_PER_PIXEL = 0.1;

const PARKING_SPACE_PRESETS = mapDisplay.spacePresets;

const OBJECT_DEFAULTS = {
  parkingLot: { width: 180, height: 120, name: "駐車場敷地" },
  excludedParkingLot: { width: 100, height: 70, name: "対象外駐車場" },
  nationalRoad: { width: 240, height: 30, name: "国道" },
  prefecturalRoad: { width: 220, height: 26, name: "県道" },
  publicRoad: { width: 180, height: 22, name: "公道" },
  parkingSpace: { width: 6, height: 12, name: "駐車区画" },
  road: { width: 90, height: 20, name: "場内車道" },
  sidewalk: { width: 75, height: 8, name: "歩道" },
  crosswalk: { width: 28, height: 10, name: "横断歩道" },
  building: { width: 90, height: 55, name: "建物" },
  buildingEntrance: { width: 8, height: 8, name: "店舗入口" },
  parkingEntrance: { width: 9, height: 9, name: "駐車場出入口" },
  stopLine: { width: 18, height: 2, name: "停止線" },
  speedBump: { width: 20, height: 3, name: "速度抑制ハンプ" },
  noEntry: { width: 7, height: 7, name: "進入禁止" },
  cartCorral: { width: 24, height: 14, name: "カート置き場" },
  bicycleParking: { width: 34, height: 16, name: "駐輪場" },
  motorcycleParking: { width: 28, height: 16, name: "二輪車置場" },
  loadingZone: { width: 48, height: 24, name: "荷捌きスペース" },
  evCharger: { width: 8, height: 8, name: "EV充電器" },
  roadSign: { width: 10, height: 12, name: "道路標識" },
  pavementMarking: {width: 12, height: 30, name:"路面標示"},
};

/*
 * 頂点を動かして自由形状に変更できるオブジェクト。
 * 建物・敷地・道路・歩道だけに限定し、標識や設備類には形変更を持たせない。
 */
const POLYGON_OBJECT_TYPES = new Set([
  "parkingLot",
  "excludedParkingLot",
  "building",
  "road",
  "sidewalk",
  "nationalRoad",
  "prefecturalRoad",
  "publicRoad",
]);

/*
 * 形変更は行わず、移動・回転・拡大縮小だけで扱うオブジェクト。
 * 将来機能を追加しても誤って頂点編集対象にしないため明示しておく。
 */
const RESIZE_ONLY_OBJECT_TYPES = new Set([
  "parkingSpace",
  "crosswalk",
  "stopLine",
  "speedBump",
  "roadSign",
  "noEntry",
  "buildingEntrance",
  "parkingEntrance",
  "cartCorral",
  "bicycleParking",
  "motorcycleParking",
  "loadingZone",
  "evCharger",
]);

const BASE_LAYER_OBJECT_TYPES = new Set([
  "parkingLot",
  "excludedParkingLot",
  "nationalRoad",
  "prefecturalRoad",
  "publicRoad",
  "road",
  "sidewalk",
  "crosswalk",
]);

/* 標識を関連付けられる道路面。 */
const ROAD_SURFACE_TYPES = new Set([
  "road",
  "nationalRoad",
  "prefecturalRoad",
  "publicRoad",
]);

/* 駐車場敷地グループの一括拡大縮小に使う対象。 */
const SITE_OBJECT_TYPES = new Set([
  "parkingLot",
  "excludedParkingLot",
]);

/*
 * 配置時に辺・中心を強く吸着させる面オブジェクト。
 * 建物・歩道・車道・駐車場敷地・外周道路を同じ基準で揃える。
 */
const STRUCTURE_SNAP_OBJECT_TYPES = new Set([
  "parkingLot",
  "excludedParkingLot",
  "building",
  "road",
  "sidewalk",
  "nationalRoad",
  "prefecturalRoad",
  "publicRoad",
]);

/* 形変更時の吸着距離は画面上8pxを基準にし、拡大率に左右されないようにする。 */
const RESHAPE_SNAP_SCREEN_DISTANCE = 8;

/*
 * 外周道路・敷地・建物などは、実際の配置に合わせてキャンバス端をまたげる。
 * 完全に見失わないよう、最低20pxだけはキャンバス内へ残す。
 */
const EDGE_OVERFLOW_OBJECT_TYPES = new Set([
  ...BASE_LAYER_OBJECT_TYPES,
  "building",
]);
const EDGE_OVERFLOW_VISIBLE_MARGIN = 20;

/** 細線オブジェクトだけは3px未満まで縮小できるようにする。 */
function getMinimumObjectSize(item) {
  if (["parkingSpace","pavementMarking"].includes(item?.objectType)) return .01;
  if (item?.objectType === "stopLine") return 0.5;
  if (item?.objectType === "speedBump") return 1;
  return 3;
}

/** オブジェクト種別に応じた移動可能範囲へ座標を収める。 */
function clampObjectPosition(item, x, y, layout) {
  const minimumSize = getMinimumObjectSize(item);
  const width = Math.max(minimumSize, Number(item.width) || 34);
  const height = Math.max(minimumSize, Number(item.height) || 34);
  const canvasWidth = Math.max(1, Number(layout?.canvas?.width) || DEFAULT_CANVAS_WIDTH);
  const canvasHeight = Math.max(1, Number(layout?.canvas?.height) || DEFAULT_CANVAS_HEIGHT);

  if (item.objectType === "parkingSpace" && item.rotation) {
    const {rx, ry} = parkingExtents(item, item.rotation);
    const cx = Math.max(rx, Math.min(canvasWidth-rx, x+width/2));
    const cy = Math.max(ry, Math.min(canvasHeight-ry, y+height/2));
    return {x:cx-width/2, y:cy-height/2};
  }
  if (EDGE_OVERFLOW_OBJECT_TYPES.has(item.objectType)) {
    const visibleX = Math.min(EDGE_OVERFLOW_VISIBLE_MARGIN, width);
    const visibleY = Math.min(EDGE_OVERFLOW_VISIBLE_MARGIN, height);
    return {
      x: Math.max(-width + visibleX, Math.min(canvasWidth - visibleX, Number(x) || 0)),
      y: Math.max(-height + visibleY, Math.min(canvasHeight - visibleY, Number(y) || 0)),
    };
  }

  return {
    x: Math.max(0, Math.min(Math.max(0, canvasWidth - width), Number(x) || 0)),
    y: Math.max(0, Math.min(Math.max(0, canvasHeight - height), Number(y) || 0)),
  };
}

/* 画面全体で共有する編集状態。layouts は facilityId をキーにしたレイアウト辞書。 */
const state = {
  // 研究サンプルの分類にかかわらず、登録済み施設をすべて選択できる。
  facilities: [...(window.ADMIN_FACILITY_CATALOG?.facilities ?? [])],
  layouts: {},
  facilityId: null,
  selectedUid: null,
  /* move=移動 / resize=拡大縮小 / reshape=多角形の頂点編集 */
  editMode: "move",
  drag: null,
  resize: null,
  vertexDrag: null,
  backgroundEdit: false,
  backgroundDrag: null,

  /*
   * viewScale は編集画面だけの倍率。
   * レイアウト座標そのものは変えず、航空写真と全オブジェクトをまとめて拡大する。
   */
  viewScale: 1,
  remoteAccessToken: null,
  remoteRefreshToken: null,
  remoteExpiresAt: 0,
  remoteSyncTimers: new Map(),
  remoteSyncQueues: new Map(),
  localRevision: 0,
  remoteSessionRevision: 0,
};

/* 頻繁に参照するDOM要素を初期化時にまとめて保持する。 */
const elements = {
  localSaveStatus: document.querySelector("#local-save-status"),
  prefectureSelect: document.querySelector("#prefecture-select"),
  municipalitySelect: document.querySelector("#municipality-select"),
  facilitySelect: document.querySelector("#facility-select"),
  facilityId: document.querySelector("#facility-id"),
  facilityAddress: document.querySelector("#facility-address"),
  canvas: document.querySelector("#map-canvas"),
  canvasScroll: document.querySelector("#canvas-scroll"),
  canvasStage: document.querySelector("#canvas-stage"),
  editorZoomRange: document.querySelector("#editor-zoom-range"),
  editorZoomOutput: document.querySelector("#editor-zoom-output"),
  editModeHelp: document.querySelector("#edit-mode-help"),
  canvasWidth: document.querySelector("#canvas-width"),
  canvasHeight: document.querySelector("#canvas-height"),
  canvasScale: document.querySelector("#canvas-scale"),
  backgroundType: document.querySelector("#background-type"),
  backgroundLatitude: document.querySelector("#background-latitude"),
  backgroundLongitude: document.querySelector("#background-longitude"),
  backgroundZoom: document.querySelector("#background-zoom"),
  backgroundOpacity: document.querySelector("#background-opacity"),
  backgroundStatus: document.querySelector("#background-status"),
  backgroundEditButton: document.querySelector("#background-edit-button"),
  snapEnabled: document.querySelector("#snap-enabled"),
  parkingSnapStrong: document.querySelector("#parking-snap-strong"),
  siteSnapStrong: document.querySelector("#site-snap-strong"),
  baseLayerLock: document.querySelector("#base-layer-lock"),
  gridVisible: document.querySelector("#grid-visible"),
  gridSize: document.querySelector("#grid-size"),
  orthogonalSnap: document.querySelector("#orthogonal-snap"),
  adjacentCount: document.querySelector("#adjacent-count"),
  newParkingSpaceType: document.querySelector("#new-parking-space-type"),
  cloudStatus: document.querySelector("#cloud-sync-status"),
  cloudEmail: document.querySelector("#cloud-email"),
  cloudPassword: document.querySelector("#cloud-password"),
  emptySettings: document.querySelector("#empty-settings"),
  form: document.querySelector("#object-form"),
  uid: document.querySelector("#object-uid"),
  type: document.querySelector("#object-type"),
  name: document.querySelector("#object-name"),
  x: document.querySelector("#object-x"),
  y: document.querySelector("#object-y"),
  rotation: document.querySelector("#object-rotation"),
  width: document.querySelector("#object-width"),
  height: document.querySelector("#object-height"),
  widthField: document.querySelector("#width-field"),
  heightField: document.querySelector("#height-field"),
  parkingSpaceSettings: document.querySelector("#parking-space-settings"),
  spaceNumber: document.querySelector("#space-number"),
  spaceGroup: document.querySelector("#space-group"),
  spaceGroupKind: document.querySelector("#space-group-kind"),
  spacePreview: document.querySelector("#space-display-preview"),
  spaceNumberError: document.querySelector("#space-number-error"),
  spaceType: document.querySelector("#space-type"),
  spaceStatus: document.querySelector("#space-status"),
  spaceMarkingStyle: document.querySelector("#space-marking-style"),
  spaceMarkingColor: document.querySelector("#space-marking-color"),
  spaceMarkingWidth: document.querySelector("#space-marking-width"),
  spaceMarkingWidthOutput: document.querySelector("#space-marking-width-output"),
  roadSettings: document.querySelector("#road-settings"),
  roadDirection: document.querySelector("#road-direction"),
  parkingEntranceSettings: document.querySelector("#parking-entrance-settings"),
  parkingAccessType: document.querySelector("#parking-access-type"),
  buildingEntranceSettings: document.querySelector("#building-entrance-settings"),
  entranceType: document.querySelector("#entrance-type"),
  publicAccess: document.querySelector("#public-access"),
  wheelchairAccessible: document.querySelector("#wheelchair-accessible"),
  guideTarget: document.querySelector("#guide-target"),
  buildingId: document.querySelector("#building-id"),
  buildingIdOptions: document.querySelector("#building-id-options"),
  buildingIdHelp: document.querySelector("#building-id-help"),
  destinationBuildingSelect: document.querySelector("#destination-building-select"),
  buildingSettings: document.querySelector("#building-settings"),
  buildingDestination: document.querySelector("#building-destination"),
  buildingObjectId: document.querySelector("#building-object-id"),
  buildingLabelAutoScale: document.querySelector("#building-label-auto-scale"),
  buildingLabelFontSize: document.querySelector("#building-label-font-size"),
  buildingLabelFontSizeOutput: document.querySelector("#building-label-font-size-output"),
  roadSignSettings: document.querySelector("#road-sign-settings"),
  roadSignType: document.querySelector("#road-sign-type"),
  roadSignRouteNumber: document.querySelector("#road-sign-route-number"),
  roadSignPrefecture: document.querySelector("#road-sign-prefecture"),
  routeNumberField: document.querySelector("#route-number-field"),
  routePrefectureField: document.querySelector("#route-prefecture-field"),
  roadSignHelp: document.querySelector("#road-sign-help"),
  themeButton: document.querySelector("#theme-button"),
};

/* =========================================================
   レイアウトの生成・取得
   ========================================================= */

function getFacilityDisplayName(facility) {
  return facility?.displayName || facility?.name || "";
}

function getCurrentLayout() {
  return state.layouts[state.facilityId] ?? null;
}

/**
 * 店舗のID・名称・住所・revisionを結合し、レイアウトがどの実店舗用か識別する。
 * 同じtarget IDの店舗を差し替えた場合に、旧店舗の配置を誤利用しないために使う。
 */
function getFacilityIdentityKey(facility) {
  if (!facility) {
    return null;
  }
  return [
    facility.id,
    facility.name,
    facility.address ?? "",
    facility.facilityRevision ?? 1,
  ].join("|");
}

/**
 * 選択施設と保存済みレイアウトの店舗識別情報を照合する。
 * revision 2以上の置換店舗で旧レイアウトが残っている場合だけ、
 * 背景・配置オブジェクトを新店舗用の空レイアウトへ初期化する。
 */
function ensureLayoutMatchesFacility(facility) {
  if (!facility) {
    return null;
  }

  const layout = ensureLayout(facility.id);
  const identityKey = getFacilityIdentityKey(facility);

  if (Number(facility.facilityRevision) >= 2
      && layout.facilityIdentityKey !== identityKey) {
    state.layouts[facility.id] = {
      schemaVersion: 1,
      facilityId: facility.id,
      facilityIdentityKey: identityKey,
      canvas: { width: DEFAULT_CANVAS_WIDTH, height: DEFAULT_CANVAS_HEIGHT, scaleMetersPerPixel: SCHEMATIC_METERS_PER_PIXEL },
      canvasSizeVersion: CANVAS_SIZE_VERSION,
      mapMode: "schematic",
      background: null,
      objects: [],
    };
    saveLocal();
    return state.layouts[facility.id];
  }

  if (!layout.facilityIdentityKey) {
    layout.facilityIdentityKey = identityKey;
  }

  return layout;
}

/** 従来の初期寸法のまま残っているオブジェクトだけ、新しい小型初期寸法へ移行する。 */
function migrateLegacyObjectDefaults(layout) {
  if (!layout || Number(layout.objectDefaultsVersion) >= OBJECT_DEFAULTS_VERSION) {
    return false;
  }

  const previousVersion = Number(layout.objectDefaultsVersion) || 1;
  const previousDefaults = previousVersion >= 10
    ? V10_OBJECT_DEFAULTS
    : previousVersion >= 9
      ? V9_OBJECT_DEFAULTS
      : previousVersion >= 8
      ? V8_OBJECT_DEFAULTS
      : previousVersion >= 7
      ? V7_OBJECT_DEFAULTS
      : previousVersion >= 6
      ? V6_OBJECT_DEFAULTS
      : previousVersion >= 5
        ? V5_OBJECT_DEFAULTS
      : previousVersion >= 4
        ? V4_OBJECT_DEFAULTS
        : previousVersion >= 3
          ? V3_OBJECT_DEFAULTS
          : previousVersion >= 2
            ? V2_OBJECT_DEFAULTS
            : LEGACY_OBJECT_DEFAULTS;
  let changed = false;

  (layout.objects ?? []).forEach((item) => {
    const previous = previousDefaults[item.objectType];
    const current = OBJECT_DEFAULTS[item.objectType];
    if (!previous || !current) {
      return;
    }

    const matchesPreviousSize =
      Number(item.width) === previous.width &&
      Number(item.height) === previous.height;
    const sizeActuallyChanges =
      previous.width !== current.width ||
      previous.height !== current.height;

    if (!matchesPreviousSize || !sizeActuallyChanges) {
      return;
    }

    /*
     * 多角形をユーザーがすでに変形している場合は自動縮小しない。
     * 未編集の四角形（四隅が外接矩形と一致）だけを安全に移行する。
     */
    if (POLYGON_OBJECT_TYPES.has(item.objectType) && Array.isArray(item.polygonPoints)) {
      const expected = [
        [0, 0],
        [previous.width, 0],
        [previous.width, previous.height],
        [0, previous.height],
      ];
      const isDefaultRectangle =
        item.polygonPoints.length === 4 &&
        item.polygonPoints.every((point, index) =>
          Number(point.x) === expected[index][0] &&
          Number(point.y) === expected[index][1]
        );
      if (!isDefaultRectangle) {
        return;
      }
    }

    const centerX = Number(item.x || 0) + previous.width / 2;
    const centerY = Number(item.y || 0) + previous.height / 2;
    const scaleX = current.width / previous.width;
    const scaleY = current.height / previous.height;

    if (Array.isArray(item.polygonPoints)) {
      item.polygonPoints = item.polygonPoints.map((point) => ({
        x: Number(point.x) * scaleX,
        y: Number(point.y) * scaleY,
      }));
    }

    item.width = current.width;
    item.height = current.height;
    item.x = Math.round((centerX - current.width / 2) * 100) / 100;
    item.y = Math.round((centerY - current.height / 2) * 100) / 100;
    changed = true;
  });

  if (previousVersion < 10) {
    (layout.objects ?? []).forEach((item) => {
      if (item.objectType !== "parkingSpace") return;

      const width = Number(item.markingWidth);
      if (!Number.isFinite(width)
          || Math.abs(width - 1) < 0.0001
          || Math.abs(width - 0.5) < 0.0001
          || Math.abs(width - 0.4) < 0.0001) {
        item.markingWidth = 0.35;
        changed = true;
      }
    });
  }

  layout.objectDefaultsVersion = OBJECT_DEFAULTS_VERSION;
  return changed;
}

/** facilityId に対応する編集用レイアウトを取得し、未作成なら初期状態を生成する。 */
function ensureLayout(facilityId) {
  if (!state.layouts[facilityId]) {
    state.layouts[facilityId] = {
      schemaVersion: 1,
      facilityId,
      canvas: { width: DEFAULT_CANVAS_WIDTH, height: DEFAULT_CANVAS_HEIGHT, scaleMetersPerPixel: SCHEMATIC_METERS_PER_PIXEL },
      canvasSizeVersion: CANVAS_SIZE_VERSION,
      mapMode: "schematic",
      background: null,
      objects: [],
    };
  }
  const layout = state.layouts[facilityId];
  layout.objects = Array.isArray(layout.objects) ? layout.objects : [];
  layout.canvas ??= {};
  layout.canvas.width = Number(layout.canvas.width) > 0 ? Number(layout.canvas.width) : DEFAULT_CANVAS_WIDTH;
  layout.canvas.height = Number(layout.canvas.height) > 0 ? Number(layout.canvas.height) : DEFAULT_CANVAS_HEIGHT;
  migrateLegacyObjectDefaults(layout);
  if ((Number(layout.canvasSizeVersion) || 1) < CANVAS_SIZE_VERSION) {
    if ((Number(layout.canvas.width) || 1000) <= 1000) {
      layout.canvas.width = DEFAULT_CANVAS_WIDTH;
    }
    if ((Number(layout.canvas.height) || 700) <= 700) {
      layout.canvas.height = DEFAULT_CANVAS_HEIGHT;
    }
    layout.canvasSizeVersion = CANVAS_SIZE_VERSION;
  }
  layout.mapMode = layout.background ? "hybrid" : (layout.mapMode ?? "schematic");
  if (!Number.isFinite(layout.canvas?.scaleMetersPerPixel) || layout.canvas.scaleMetersPerPixel <= 0) {
    layout.canvas.scaleMetersPerPixel = SCHEMATIC_METERS_PER_PIXEL;
  }

  // 寸法の移行は上のバージョン付き処理だけで行う。再描画で手動編集を戻さない。
  return layout;
}

/** キャンバス上で現在選択されているオブジェクトを取得する。 */
function getSelectedObject() {
  return getCurrentLayout()?.objects.find((item) => item.uid === state.selectedUid) ?? null;
}

/** オブジェクト種別ごとに重複しない内部IDを生成する。 */
function createUid(type) {
  const prefix = {
    parkingLot: "parking_lot",
    excludedParkingLot: "excluded_parking_lot",
    nationalRoad: "national_road",
    prefecturalRoad: "prefectural_road",
    publicRoad: "public_road",
    parkingSpace: "space",
    road: "road",
    sidewalk: "sidewalk",
    crosswalk: "crosswalk",
    building: "building",
    buildingEntrance: "entrance",
      parkingEntrance: "parking_entrance",
    stopLine: "stop_line",
    speedBump: "speed_bump",
    noEntry: "no_entry",
    cartCorral: "cart",
    bicycleParking: "bicycle",
    motorcycleParking: "motorcycle",
    loadingZone: "loading",
    evCharger: "ev_charger",
    roadSign: "road_sign",
  }[type] ?? "object";
  const used = new Set(getCurrentLayout()?.objects.map((item) => item.uid) ?? []);
  let number = 1;
  while (used.has(`${prefix}_${String(number).padStart(3, "0")}`)) {
    number += 1;
  }
  return `${prefix}_${String(number).padStart(3, "0")}`;
}

/** 駐車枠の種類に応じた表示名の接頭辞を返す。 */
function getParkingSpaceLabel(spaceType) {
  return ({standard:"普通車",compact:"軽",accessible:"車椅子",ev:"EV",priority:"優先"})[spaceType] || mapDisplay.spaceTypeLabel(spaceType);
}

/** 建物外形に合わせた名称ラベルの文字サイズを返す。手動指定時は保存値を優先する。 */
function getBuildingLabelFontSize(item) {
  return mapDisplay.labelSize(item);

}

/**
 * 現在レイアウトで未使用の最小の駐車枠番号を返す。
 * 内部UIDとは分離し、削除後の作り直しで001から再利用できるようにする。
 */
function getNextParkingSpaceNumber(layout, group = "", kind = "row") {
  const used = new Set();

  (layout?.objects ?? []).forEach((object) => {
    if (object.objectType !== "parkingSpace" || mapDisplay.groupKey(object) !== mapDisplay.groupName({spaceGroup:group,spaceGroupKind:kind})) return;

    const explicit = Number.parseInt(String(object.spaceNumber ?? ""), 10);
    if (Number.isInteger(explicit) && explicit > 0) {
      used.add(explicit);
      return;
    }

    /* 旧データは標準名末尾の番号を読み取って互換利用する。 */
    const match = String(object.name ?? "").match(/(?:普通車|軽|車椅子|EV)\s+(\d{1,4})$/);
    if (match) {
      const legacyNumber = Number.parseInt(match[1], 10);
      if (legacyNumber > 0) used.add(legacyNumber);
    }
  });

  let number = 1;
  while (used.has(number)) number += 1;
  return number;
}

/** 駐車枠へ表示番号を付与し、標準名称を更新する。 */
function assignParkingSpaceNumber(item, layout) {
  const number = getNextParkingSpaceNumber(layout, item.spaceGroup, item.spaceGroupKind);
  item.spaceNumber = String(number).padStart(3, "0");
  item.name = `${getParkingSpaceLabel(item.spaceType)} ${mapDisplay.spaceName(item)}`;
}



/** 左側ツールから指定された種類のオブジェクトをキャンバス中央へ追加する。 */
function addObject(type, options = {}) {
  if (!state.facilityId) return;
  const layout = ensureLayout(state.facilityId);
  const defaults = OBJECT_DEFAULTS[type];
  if (!defaults) {
    return;
  }
  const selectedSpaceType = options.spaceType ?? "standard";
  const anchor = getSelectedObject();
  const adjacent = type === "parkingSpace" && anchor?.objectType === "parkingSpace"
    && elements.snapEnabled.checked && elements.parkingSnapStrong.checked;
  const parkingPreset = type === "parkingSpace"
    ? (PARKING_SPACE_PRESETS[selectedSpaceType] ?? PARKING_SPACE_PRESETS.standard)
    : null;
  const scale = getLayoutScale(layout);
  const initialWidth = parkingPreset ? parkingPreset.widthMeters / scale : defaults.width;
  const initialHeight = parkingPreset ? parkingPreset.lengthMeters / scale : defaults.height;
  const uid = createUid(type);
  const item = {
    uid,
    objectType: type,
    name: defaults.name,
    x: Math.round(layout.canvas.width / 2 - initialWidth / 2),
    y: Math.round(layout.canvas.height / 2 - initialHeight / 2),
    width: initialWidth,
    height: initialHeight,
    rotation: 0,
  };

  if (POLYGON_OBJECT_TYPES.has(type)) {
    item.polygonPoints = [
      { x: 0, y: 0 },
      { x: initialWidth, y: 0 },
      { x: initialWidth, y: initialHeight },
      { x: 0, y: initialHeight },
    ];
  }
  if (type === "parkingSpace") {
    item.spaceType = selectedSpaceType;
    item.status = parkingPreset.guidable ? "available" : "unavailable";
    if(selectedSpaceType==="custom")item.customSpaceLabel="専用";
    item.physicalWidthMeters = parkingPreset.widthMeters;
    item.physicalLengthMeters = parkingPreset.lengthMeters;

    /* 航空写真例に合わせ、奥側を閉じて車路側を開けた細い3辺線を標準にする。 */
    item.markingStyle = parkingPreset.markingStyle || "photoStall";
    item.markingColor = parkingPreset.markingColor || "#ffffff";
    item.markingWidth = 0.15 / scale;

    if (adjacent) {
      item.spaceGroup = anchor.spaceGroup;
      item.spaceGroupKind = anchor.spaceGroupKind;
      if (selectedSpaceType === anchor.spaceType) {
        item.width = anchor.width;
        item.height = anchor.height;
        item.markingWidth = anchor.markingWidth ?? item.markingWidth;
        item.markingColor = anchor.markingColor ?? item.markingColor;
        item.markingStyle = anchor.markingStyle ?? item.markingStyle;
      }
    }
    assignParkingSpaceNumber(item, layout);
  }
  if (type === "road") {
    item.trafficDirection = options.trafficDirection ?? "twoWay";
    item.name = item.trafficDirection === "oneWay" ? "一方通行" : "車道";
  }
  if (type === "parkingEntrance") {
    item.accessType = options.accessType ?? "both";
    item.name = item.accessType === "entrance"
      ? "駐車場入口"
      : item.accessType === "exit"
        ? "駐車場出口"
        : "駐車場出入口";
  }
  if (type === "buildingEntrance") {
    Object.assign(item, {
      entranceType: "main",
      publicAccess: true,
      wheelchairAccessible: false,
      guideTarget: true,
      buildingId: "",
    });
  }
  if (type === "building") {
    const destination = options.destination;
    item.buildingId = destination?.buildingId ?? "";
    item.labelAutoScale = true;
    item.labelFontSize = getBuildingLabelFontSize(item);
    if (destination?.name) {
      item.name = destination.name;
    }
  }
  if (["nationalRoad", "prefecturalRoad"].includes(type)) {
    item.routeNumber = "";
    item.prefectureName = getCurrentFacilityRecord()?.prefecture ?? "";
  }
  if (type === "roadSign") {
    const signType = options.signType ?? "nationalRoute";
    const signDefaults = {
      nationalRoute: { name: "国道標識", routeNumber: "53" },
      prefecturalRoute: { name: "岡山県道標識", routeNumber: "96" },
      noEntry: { name: "車両進入禁止", routeNumber: "" },
      stop: { name: "一時停止", routeNumber: "" },
    }[signType] ?? { name: "道路標識", routeNumber: "" };
    item.signType = signType;
    item.routeNumber = signDefaults.routeNumber;
    item.prefectureName = getCurrentFacilityRecord()?.prefecture ?? "岡山県";
    item.name = signDefaults.name;
  }
  if(type === "pavementMarking") {
    item.pavementKind=options.pavementKind||"straight";
    item.name=mapDisplay.pavementNames[item.pavementKind]||"路面標示";
    item.width=1.2/scale;item.height=3/scale;item.markingColor="#ffffff";
  }
  const viewport=elements.canvasScroll;
  const firstSpace = type === "parkingSpace" && !layout.objects.length && !layout.background;
  if(viewport?.clientWidth>0 && !firstSpace) {
    item.x=Math.max(0,Math.min(layout.canvas.width-item.width,(viewport.scrollLeft+viewport.clientWidth/2-24)/state.viewScale-item.width/2));
    item.y=Math.max(0,Math.min(layout.canvas.height-item.height,(viewport.scrollTop+viewport.clientHeight/2-24)/state.viewScale-item.height/2));
  }
  if (adjacent) {
    if (!placeBeside(anchor, item, layout, ["right","left","down","up"])) return reportPlacement(true);
  } else if (elements.snapEnabled.checked) {
    Object.assign(item, clampObjectPosition(item, snapToGrid(item.x), snapToGrid(item.y), layout));
  }
  layout.objects.push(item);
  state.selectedUid = uid;
  saveLocal();
  render();
  if (firstSpace && item.width * state.viewScale < 48) {
    applyViewScale(60/item.width);
    window.ParkingEditor?.focusSelected();
  }
  if (adjacent) elements.canvas.querySelector(".map-object.selected")?.scrollIntoView({block:"nearest",inline:"nearest"});
}



/* =========================================================
   航空写真の背景
   ========================================================= */

/** Web Mercator の緯度上限内へ収める。 */
function clampLatitude(latitude) {
  return Math.max(-85.05112878, Math.min(85.05112878, latitude));
}

/** 緯度経度を指定ズームの世界ピクセル座標へ変換する。 */
function toWorldPixel(latitude, longitude, zoom) {
  const size = 256 * (2 ** zoom);
  const lat = clampLatitude(latitude) * Math.PI / 180;
  return {
    x: ((longitude + 180) / 360) * size,
    y: (1 - Math.log(Math.tan(lat) + (1 / Math.cos(lat))) / Math.PI) / 2 * size,
  };
}

/** 世界ピクセル座標を緯度経度へ戻す。航空写真をドラッグした後の中心座標更新に使用する。 */
function fromWorldPixel(x, y, zoom) {
  const size = 256 * (2 ** zoom);
  const longitude = x / size * 360 - 180;
  const n = Math.PI - 2 * Math.PI * y / size;
  const latitude = 180 / Math.PI * Math.atan(Math.sinh(n));
  return { latitude, longitude };
}

/** 現在の背景設定を入力欄へ反映する。 */
function updateBackgroundControls(layout) {
  const background = layout.background;
  elements.backgroundType.value = background?.type ?? "none";
  elements.backgroundLatitude.value = Number.isFinite(background?.centerLat) ? background.centerLat : "";
  elements.backgroundLongitude.value = Number.isFinite(background?.centerLng) ? background.centerLng : "";
  elements.backgroundZoom.value = Number.isFinite(background?.zoom) ? background.zoom : 18;
  elements.backgroundOpacity.value = Number.isFinite(background?.opacity) ? background.opacity : 0.75;
}

/**
 * 1枚分の航空写真タイルを生成する。
 *
 * 全国最新写真はズーム14～18を使うが、場所によって高倍率側の画像が
 * 取得できないことがある。その場合は同じ場所の1段低いズーム画像を
 * 切り出して拡大し、空白部分が残らないよう14まで順番にフォールバックする。
 */
const GSI_PHOTO_SOURCES = Object.freeze({
  "gsi-seamlessphoto": {
    id: "seamlessphoto",
    extension: "jpg",
    label: "全国最新写真（シームレス）",
  },
  "gsi-ort": {
    id: "ort",
    extension: "jpg",
    label: "電子国土基本図（オルソ画像）",
  },
  "gsi-airphoto": {
    id: "airphoto",
    extension: "png",
    label: "簡易空中写真",
  },
});

/**
 * 1枚分の航空写真タイルを生成する。
 * 選択した写真レイヤーのZL18を最優先し、欠損時だけ低いズームへフォールバックする。
 */
function createBackgroundTile(targetX, targetY, targetZoom, backgroundType) {
  const tile = document.createElement("div");
  tile.className = "satellite-tile";
  const source = GSI_PHOTO_SOURCES[backgroundType] ?? GSI_PHOTO_SOURCES["gsi-seamlessphoto"];

  function loadCandidate(candidateZoom) {
    if (candidateZoom < 14) {
      tile.classList.add("is-missing");
      tile.dataset.quality = "missing";
      return;
    }

    const zoomDifference = targetZoom - candidateZoom;
    const scale = 2 ** zoomDifference;
    const candidateTileCount = 2 ** candidateZoom;
    const parentX = Math.floor(targetX / scale);
    const parentY = Math.floor(targetY / scale);
    const wrappedParentX = ((parentX % candidateTileCount) + candidateTileCount) % candidateTileCount;
    const offsetX = targetX - parentX * scale;
    const offsetY = targetY - parentY * scale;

    const image = document.createElement("img");
    image.alt = "";
    image.draggable = false;
    image.decoding = "async";
    image.loading = "eager";
    image.style.width = `${256 * scale}px`;
    image.style.height = `${256 * scale}px`;
    image.style.left = `${-offsetX * 256}px`;
    image.style.top = `${-offsetY * 256}px`;

    image.addEventListener("load", () => {
      tile.dataset.loadedZoom = String(candidateZoom);
      tile.dataset.source = source.id;
      tile.dataset.quality = candidateZoom === targetZoom ? "native" : "fallback";
      if (candidateZoom < targetZoom) {
        tile.dataset.fallbackZoom = String(candidateZoom);
      }
    }, { once: true });

    image.addEventListener("error", () => {
      image.remove();
      loadCandidate(candidateZoom - 1);
    }, { once: true });

    image.src =
      `https://cyberjapandata.gsi.go.jp/xyz/${source.id}/${candidateZoom}/${wrappedParentX}/${parentY}.${source.extension}`;
    tile.append(image);
  }

  loadCandidate(targetZoom);
  return tile;
}

/** 国土地理院の航空写真タイルをキャンバス全面へ描画する。 */
function renderBackground(layout) {
  const background = layout.background;
  if (!background || !GSI_PHOTO_SOURCES[background.type]) {
    return;
  }
  if (!Number.isFinite(background.centerLat) || !Number.isFinite(background.centerLng)) {
    return;
  }

  const zoom = Math.max(14, Math.min(18, Math.round(background.zoom ?? 18)));
  const tileCount = 2 ** zoom;
  const center = toWorldPixel(background.centerLat, background.centerLng, zoom);
  const topLeftX = center.x - layout.canvas.width / 2;
  const topLeftY = center.y - layout.canvas.height / 2;

  /*
   * キャンバス外周に1タイル分余計に読み込む。
   * 高倍率時・背景ドラッグ時でも端に一瞬空白が出にくくするため。
   */
  const startTileX = Math.floor(topLeftX / 256) - 1;
  const endTileX = Math.floor((topLeftX + layout.canvas.width) / 256) + 1;
  const startTileY = Math.floor(topLeftY / 256) - 1;
  const endTileY = Math.floor((topLeftY + layout.canvas.height) / 256) + 1;

  const layer = document.createElement("div");
  layer.className = "satellite-layer";
  layer.style.opacity = String(background.opacity ?? 0.75);

  for (let tileY = startTileY; tileY <= endTileY; tileY += 1) {
    if (tileY < 0 || tileY >= tileCount) {
      continue;
    }

    for (let tileX = startTileX; tileX <= endTileX; tileX += 1) {
      const wrappedX = ((tileX % tileCount) + tileCount) % tileCount;
      const tile = createBackgroundTile(wrappedX, tileY, zoom, background.type);

      /*
       * 1pxだけ重ねて描画することで、ブラウザーの小数丸めによる
       * タイル境界の細い隙間を防ぐ。
       */
      tile.style.left = `${tileX * 256 - topLeftX - 0.5}px`;
      tile.style.top = `${tileY * 256 - topLeftY - 0.5}px`;
      tile.style.width = "257px";
      tile.style.height = "257px";

      layer.append(tile);
    }
  }

  elements.canvas.append(layer);
}

/** 航空写真が未設定の場合、施設座標または入力済み座標を使って初期表示する。 */
function enableBackground() {
  const layout = getCurrentLayout();
  const facility = getCurrentFacilityRecord();
  if (!layout) {
    return;
  }

  /*
   * 背景未設定時は確認済み店舗所在地を使う。
   * 手入力欄の偶然残っていた値を自動採用しない。
   */
  if (!layout.background) {
    void locateFacilityForBackground(facility, layout);
    return;
  }

  layout.background.type = GSI_PHOTO_SOURCES[layout.background.type] ? layout.background.type : "gsi-seamlessphoto";
  layout.mapMode = "hybrid";
  saveLocal();
  render();
  elements.backgroundStatus.textContent =
    "航空写真を表示しました。「写真を動かす」で位置合わせできます。";
}

/** 写真調整モードを切り替える。調整中はオブジェクトより背景操作を優先する。 */
function toggleBackgroundEdit() {
  const layout = getCurrentLayout();
  if (!layout?.background) {
    enableBackground();
  }
  if (!getCurrentLayout()?.background) {
    return;
  }
  state.backgroundEdit = !state.backgroundEdit;
  elements.backgroundEditButton.setAttribute("aria-pressed", String(state.backgroundEdit));
  elements.backgroundEditButton.textContent = state.backgroundEdit ? "写真調整を終了" : "写真を動かす";
  elements.canvas.classList.toggle("is-background-editing", state.backgroundEdit);
  elements.backgroundStatus.textContent = state.backgroundEdit
    ? "写真調整中：航空写真をドラッグ、ホイールまたは＋/－で拡大縮小できます。"
    : "オブジェクト編集に戻りました。";
}

/** 航空写真のズーム値を1段階変更する。 */
function changeBackgroundZoom(delta) {
  const layout = getCurrentLayout();
  if (!layout?.background) {
    enableBackground();
  }
  if (!layout?.background) {
    return;
  }
  if(layout.objects.length && layout.canvas.scaleSource==="photo") {
    elements.backgroundStatus.textContent="配置後の拡大は「表示倍率」を使ってください。写真倍率は固定しています。";return;
  }
  layout.background.zoom = Math.max(14, Math.min(18, Math.round((layout.background.zoom ?? 18) + delta)));
  saveLocal();
  render();
}

/** 写真調整モードで背景のドラッグを開始する。 */
function startBackgroundDrag(event) {
  const layout = getCurrentLayout();
  if (!state.backgroundEdit || !layout?.background || event.button !== 0) {
    return false;
  }
  const zoom = layout.background.zoom ?? 18;
  state.backgroundDrag = {
    pointerId: event.pointerId,
    startClientX: event.clientX,
    startClientY: event.clientY,
    centerWorld: toWorldPixel(layout.background.centerLat, layout.background.centerLng, zoom),
    zoom,
  };
  elements.canvas.setPointerCapture(event.pointerId);
  elements.canvas.classList.add("is-panning");
  event.preventDefault();
  return true;
}

/** 背景ドラッグ中は画像レイヤーだけを追従させ、軽い操作感を保つ。 */
function moveBackgroundDrag(event) {
  if (!state.backgroundDrag || event.pointerId !== state.backgroundDrag.pointerId) {
    return;
  }
  /*
   * キャンバス全体がviewScaleで拡大されているため、画面上の移動量を
   * 論理キャンバス座標へ戻してから背景レイヤーへ適用する。
   */
  const dx = (event.clientX - state.backgroundDrag.startClientX) / state.viewScale;
  const dy = (event.clientY - state.backgroundDrag.startClientY) / state.viewScale;
  const layer = elements.canvas.querySelector(".satellite-layer");
  if (layer) {
    layer.style.transform = `translate(${dx}px, ${dy}px)`;
  }
}

/** 背景ドラッグ終了時に移動量を緯度経度へ変換して保存する。 */
function endBackgroundDrag(event) {
  if (!state.backgroundDrag || event.pointerId !== state.backgroundDrag.pointerId) {
    return false;
  }
  const layout = getCurrentLayout();
  /* 高倍率編集でもカーソル移動量と地図移動量が一致するよう倍率で補正する。 */
  const dx = (event.clientX - state.backgroundDrag.startClientX) / state.viewScale;
  const dy = (event.clientY - state.backgroundDrag.startClientY) / state.viewScale;
  const center = state.backgroundDrag.centerWorld;
  const next = fromWorldPixel(center.x - dx, center.y - dy, state.backgroundDrag.zoom);
  layout.background.centerLat = next.latitude;
  layout.background.centerLng = next.longitude;

  /*
   * 店舗住所から自動設定した後に管理者が写真を動かした場合は、
   * その調整を明示して次回の通常表示で勝手に上書きしない。
   */
  layout.background.manuallyAdjusted = true;
  layout.background.locatedBy = "manual-adjustment";
  state.backgroundDrag = null;
  elements.canvas.classList.remove("is-panning");
  saveLocal();
  render();
  return true;
}

/** 背景設定を保存して再描画する。 */
function applyBackgroundSettings() {
  const layout = getCurrentLayout();
  if (!layout) {
    return;
  }

  if (elements.backgroundType.value === "none") {
    layout.background = null;
    layout.mapMode = "schematic";
    saveLocal();
    render();
    return;
  }

  const centerLat = Number(elements.backgroundLatitude.value);
  const centerLng = Number(elements.backgroundLongitude.value);
  const zoom = Number(elements.backgroundZoom.value);
  const opacity = Number(elements.backgroundOpacity.value);

  if (!Number.isFinite(centerLat) || !Number.isFinite(centerLng)
      || Math.abs(centerLat) > 90 || Math.abs(centerLng) > 180) {
    elements.backgroundStatus.textContent = "緯度・経度を入力してください。";
    return;
  }

  if(layout.objects.length && layout.canvas.scaleSource==="photo" && zoom!==layout.background?.zoom) {
    elements.backgroundStatus.textContent="配置後の拡大は表示倍率を使ってください。";return;
  }
  layout.background = {
    type: GSI_PHOTO_SOURCES[elements.backgroundType.value] ? elements.backgroundType.value : "gsi-seamlessphoto",
    centerLat,
    centerLng,
    zoom: Math.max(14, Math.min(18, Math.round(zoom || 18))),
    opacity: Math.max(0.15, Math.min(1, opacity || 0.75)),
    locatedBy: "manual-coordinate",
    manuallyAdjusted: true,
  };
  layout.mapMode = "hybrid";
  elements.backgroundStatus.textContent = "航空写真を更新しました。背景を合わせてからオブジェクトを配置してください。";
  saveLocal();
  render();
}

/** ブラウザーの現在地を航空写真の中心に設定する。 */
function useCurrentLocationForBackground() {
  if (!navigator.geolocation) {
    elements.backgroundStatus.textContent = "このブラウザーでは現在地を取得できません。";
    return;
  }
  const requestedFacilityId = state.facilityId;
  elements.backgroundStatus.textContent = "現在地を取得しています…";
  navigator.geolocation.getCurrentPosition(
    (position) => {
      // GPS取得待ちに別施設へ切り替わった場合、他施設を誤って上書きしない。
      if (state.facilityId !== requestedFacilityId) return;
      elements.backgroundType.value = "gsi-seamlessphoto";
      elements.backgroundLatitude.value = position.coords.latitude.toFixed(6);
      elements.backgroundLongitude.value = position.coords.longitude.toFixed(6);
      elements.backgroundZoom.value = 18;
      applyBackgroundSettings();
      const layout = getCurrentLayout();
      if (layout?.background) {
        layout.background.locatedBy = "current-location";
        layout.background.manuallyAdjusted = true;
        saveLocal();
      }
    },
    () => {
      elements.backgroundStatus.textContent = "現在地を取得できませんでした。緯度・経度を直接入力してください。";
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 30000 },
  );
}


/* =========================================================
   オブジェクトの直接操作・吸着・連続生成
   ========================================================= */

/** 編集倍率を25%～3200%へ制限し、写真とオブジェクトを同じ倍率で表示する。 */
function applyViewScale(scale, preserveCenter = false) {
  if (state.drag || state.resize || state.vertexDrag) return;
  const layout = getCurrentLayout();
  if (!layout || !elements.canvasStage) {
    return;
  }

  const nextScale = Math.max(0.25, Math.min(128, Number(scale) || 1));
  const scroll = elements.canvasScroll;
  let centerX = null;
  let centerY = null;

  if (preserveCenter && scroll) {
    centerX = (scroll.scrollLeft + scroll.clientWidth / 2) / state.viewScale;
    centerY = (scroll.scrollTop + scroll.clientHeight / 2) / state.viewScale;
  }

  state.viewScale = nextScale;
  elements.canvas.querySelectorAll(".map-object").forEach(node => {const item=layout.objects.find(o=>o.uid===node.dataset.uid);if(item)node.dataset.smallEditing=String(Math.min(item.width,item.height)*nextScale<32);});
  /* 編集補助UIだけは画面上の太さ・大きさを一定にし、高倍率時の肥大化を防ぐ。 */
  elements.canvas.style.setProperty("--ui-polygon-stroke", `${0.8 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-selection-stroke", `${1 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-resize-handle-size", `${12 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-resize-handle-border", `${1 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-polygon-hit-size", `${8 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-polygon-vertex-visual-size", `${7 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-polygon-add-visual-size", `${6 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-polygon-add-font-size", `${5 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-polygon-add-outline", `${0.4 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-polygon-hover-size", `${7 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-polygon-add-hover-size", `${7 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-polygon-add-hover-font-size", `${5 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-grid-fine-line", `${0.45 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-grid-meter-line", `${0.65 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-grid-major-line", `${0.9 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-parking-number-font-size", `${7 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-parking-number-pad-x", `${2 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-parking-number-pad-y", `${1 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-parking-number-bottom", `${-9 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-parking-number-border", `${0.5 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-parking-number-radius", `${2 / nextScale}px`);
  elements.canvas.style.setProperty("--ui-parking-type-font-size", `${6 / nextScale}px`);
  elements.canvas.style.transform = `scale(${nextScale})`;
  elements.canvasStage.style.width = `${layout.canvas.width * nextScale}px`;
  elements.canvasStage.style.height = `${layout.canvas.height * nextScale}px`;
  elements.editorZoomRange.value = String(Math.round(nextScale * 100));
  elements.editorZoomOutput.value = `${Math.round(nextScale * 100)}%`;
  elements.editorZoomOutput.textContent = `${Math.round(nextScale * 100)}%`;
  updateGridAppearance();

  if (preserveCenter && scroll && centerX !== null && centerY !== null) {
    scroll.scrollLeft = Math.max(0, centerX * nextScale - scroll.clientWidth / 2);
    scroll.scrollTop = Math.max(0, centerY * nextScale - scroll.clientHeight / 2);
  }
}

/** 編集倍率を現在値から指定量だけ変更する。 */
function changeViewScale(delta) {
  applyViewScale(state.viewScale + delta, true);
}

/* 編集モードごとの操作説明。モードは保存データには含めず、管理画面だけの状態として扱う。 */
const EDIT_MODE_HELP = Object.freeze({move:"ドラッグ：移動 · 白いハンドル：サイズ · Alt：位置合わせを一時OFF",resize:"白いハンドルでサイズ変更。Altで位置合わせを一時OFF。",reshape:"頂点をドラッグ。辺の＋で追加、頂点をダブルクリックで削除。"});

/** 「敷地・道路をロック」の対象で、現在ロック中か判定する。 */
function isObjectLocked(item) {
  return Boolean(
    item
    && BASE_LAYER_OBJECT_TYPES.has(item.objectType)
    && elements.baseLayerLock?.checked === true
  );
}

/** 現在のモードで選択中オブジェクトを実際に編集できるか判定する。 */
function canEditSelectionInCurrentMode(item = getSelectedObject()) {
  if (!item || isObjectLocked(item)) return false;

  if (state.editMode === "resize") return true;
  if (state.editMode === "reshape") return POLYGON_OBJECT_TYPES.has(item.objectType);
  return false;
}

/** 編集モードのボタン表示・キャンバス状態・説明文を同期する。 */
function updateEditModeUi() {
  document.querySelectorAll("[data-edit-mode]").forEach((button) => {
    const active = button.dataset.editMode === state.editMode;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-pressed", String(active));
  });

  elements.canvas.dataset.editMode = state.editMode;

  if (elements.editModeHelp) {
    let help = EDIT_MODE_HELP[state.editMode] ?? EDIT_MODE_HELP.move;
    const selected = getSelectedObject();
    if (state.editMode === "reshape" && selected && !POLYGON_OBJECT_TYPES.has(selected.objectType)) {
      help += RESIZE_ONLY_OBJECT_TYPES.has(selected.objectType)
        ? " この図形の頂点は編集できません。「サイズ変更」を使ってください。"
        : " この図形の頂点は編集できません。";
    }
    elements.editModeHelp.textContent = help;
  }
}

/** 移動・拡大縮小・形変更を切り替え、途中のドラッグ状態を安全に解除する。 */
/** Cancel a gesture without saving intermediate positions. */
function cancelMapGesture() {
  const item=getSelectedObject(), layout=getCurrentLayout();
  if(item && state.drag) Object.assign(item,{x:state.drag.startX,y:state.drag.startY});
  if(item && state.resize){
    const r=state.resize;
    if(r.canvasWidth!=null){layout.canvas.width=r.canvasWidth;layout.canvas.height=r.canvasHeight;}
    Object.assign(item,{x:r.x,y:r.y,width:r.width,height:r.height});
    if(r.polygonPoints)item.polygonPoints=structuredClone(r.polygonPoints);
    for(const saved of r.siteGroup||[]){
      const obj=layout.objects.find(o=>o.uid===saved.uid);
      if(obj){const {uid,polygonPoints,...geometry}=saved;Object.assign(obj,geometry);if(polygonPoints)obj.polygonPoints=structuredClone(polygonPoints);}
    }
  }
  if(item && state.vertexDrag?.original)item.polygonPoints=structuredClone(state.vertexDrag.original);
  state.drag=state.resize=state.vertexDrag=null;
}

function setEditMode(mode) {
  if (!Object.prototype.hasOwnProperty.call(EDIT_MODE_HELP, mode)) {
    return;
  }
  cancelMapGesture();
  state.editMode = mode;
  elements.canvas.querySelectorAll(".snap-guide").forEach((node) => node.remove());
  render();
}

/** キャンバス全体が現在の編集領域へ収まる倍率へ変更する。 */
function fitViewScale() {
  const layout = getCurrentLayout();
  const scroll = elements.canvasScroll;
  if (!layout || !scroll) {
    return;
  }
  const availableWidth = Math.max(100, scroll.clientWidth - 48);
  const availableHeight = Math.max(100, scroll.clientHeight - 48);
  const scale = Math.min(
    availableWidth / layout.canvas.width,
    availableHeight / layout.canvas.height,
    1,
  );
  applyViewScale(Math.max(0.25, scale));
  scroll.scrollLeft = 0;
  scroll.scrollTop = 0;
}

/** 現在選択中の方眼グリッド間隔（論理px）を返す。1m=10px。 */
function getLayoutScale(layout) { return Number(layout?.canvas?.scaleMetersPerPixel)>0 ? Number(layout.canvas.scaleMetersPerPixel) : SCHEMATIC_METERS_PER_PIXEL; }
function initializePhotoScale(layout) {
  const scale=mapDisplay.metersPerPixel(layout?.background);
  if(scale && (layout.canvas.scaleSource==="photo" || (!layout.objects.length && !layout.canvas.scaleSource))) {
    layout.canvas.scaleMetersPerPixel=scale;layout.canvas.scaleSource="photo";
  }
}

function getGridSize() {
  const value = Number(elements.gridSize?.value);
  return (Number.isFinite(value) && value > 0 ? value : 2) * SCHEMATIC_METERS_PER_PIXEL / getLayoutScale(getCurrentLayout());
}

/** 方眼グリッドの表示・間隔をCSS変数へ反映する。 */
function updateGridAppearance() {
  const size = getGridSize();
  const visible = elements.gridVisible?.checked !== false;
  const fineGridVisible = size * state.viewScale >= 3;
  const layout = getCurrentLayout();

  /*
   * 方眼をキャンバス原点へ固定し、敷地の移動中に背景まで動いて見えるのを防ぐ。
   */
  const originX = 0;
  const originY = 0;

  elements.canvas.classList.toggle("grid-hidden", !visible);
  elements.canvas.style.setProperty("--grid-size", `${size}px`);
  elements.canvas.style.setProperty(
    "--ui-grid-fine-color",
    fineGridVisible ? "rgb(148 163 184 / 14%)" : "transparent",
  );
  elements.canvas.style.setProperty("--meter-grid-size", `${1/getLayoutScale(layout)}px`);
  elements.canvas.style.setProperty("--major-grid-size", `${5/getLayoutScale(layout)}px`);
  elements.canvas.style.setProperty("--grid-origin-x", `${originX}px`);
  elements.canvas.style.setProperty("--grid-origin-y", `${originY}px`);
}

/** 指定値を現在のグリッドへ丸める。 */

function snapToGrid(value) {
  if (!elements.snapEnabled?.checked) {
    return value;
  }
  const grid = getGridSize();
  return Math.round(value / grid) * grid;
}

/** 選択中の図形を基準に、平行な辺を持つ図形の中心と寸法を求める。 */
function nearbyShapes(item, box) {
  const parking = item.objectType === "parkingSpace";
  if (parking ? !elements.parkingSnapStrong.checked
      : !elements.siteSnapStrong.checked || !STRUCTURE_SNAP_OBJECT_TYPES.has(item.objectType)) return [];
  const rotation = Number(item.rotation) || 0;
  const angle = rotation * Math.PI / 180;
  const cos = Math.cos(angle), sin = Math.sin(angle);
  const result = [];
  for (const other of getCurrentLayout()?.objects ?? []) {
    if (other.uid === item.uid || !(parking ? other.objectType === "parkingSpace"
        : STRUCTURE_SNAP_OBJECT_TYPES.has(other.objectType))) continue;
    const turns = ((Number(other.rotation) || 0) - rotation) / 90;
    if (Math.abs(turns - Math.round(turns)) > 1e-6) continue;
    const swap = Math.round(turns) % 2 !== 0;
    const width = swap ? other.height : other.width;
    const height = swap ? other.width : other.height;
    const dx = other.x + other.width/2 - (box.x + box.width/2);
    const dy = other.y + other.height/2 - (box.y + box.height/2);
    const x = cos*dx + sin*dy, y = cos*dy - sin*dx;
    const gap = Math.hypot(Math.max(0, Math.abs(x)-(width+box.width)/2),
                          Math.max(0, Math.abs(y)-(height+box.height)/2));
    if (gap * state.viewScale <= 160) result.push({uid:other.uid, x, y, width, height, gap});
  }
  return result;
}

// 遠くから見た小さな区画でも、1枠分飛び越えて吸着しないようにする。
function snapDistance(size) {
  return Math.min(8 / state.viewScale, size * .32);
}

function alignMoveAxis(size, axis, dimension, neighbors, previous) {
  const candidates = [];
  for (const other of neighbors) {
    for (const side of [-1, 1, 0]) {
      const target = other[axis] + side * other[dimension]/2;
      for (const edge of side ? [-side, side] : [0]) {
        const delta = target - edge * size/2;
        const priority = !side ? 2 : side === edge ? 1 : 0;
        const score = Math.abs(delta)*state.viewScale + priority*.7 + other.gap*state.viewScale*.02;
        candidates.push({key:other.uid+":"+side+":"+edge,delta,offset:edge*size/2,
          distance:Math.abs(delta),limit:snapDistance(size),score});
      }
    }
  }
  return ParkingArrangement.chooseSnap(candidates,previous);
}

function snapObjectPosition(item, x, y) {
  if (!elements.snapEnabled.checked) return {x, y};
  const width = item.width ?? 34, height = item.height ?? 34;
  const neighbors = nearbyShapes(item, {x, y, width, height});
  const u = alignMoveAxis(width, "x", "width", neighbors, state.drag?.snapU);
  const v = alignMoveAxis(height, "y", "height", neighbors, state.drag?.snapV);
  if (state.drag) { state.drag.snapU = u?.key; state.drag.snapV = v?.key; }
  if (!u && !v) return {x:snapToGrid(x), y:snapToGrid(y)};
  const angle = (Number(item.rotation) || 0) * Math.PI / 180;
  const cos = Math.cos(angle), sin = Math.sin(angle);
  // 方眼の補正を枠の向きに分解し、共有辺と直交する方向だけに適用する。
  const gx = snapToGrid(x)-x, gy = snapToGrid(y)-y;
  const du = u?.delta ?? (gx*cos + gy*sin);
  const dv = v?.delta ?? (gy*cos - gx*sin);
  return {x:x + du*cos - dv*sin, y:y + du*sin + dv*cos, u, v};
}

/** 反対側の辺を固定したまま、隣の辺または同じ寸法に合わせる。 */
function alignResizeAxis(requested, original, sign, axis, dimension, neighbors, minSize, previous) {
  if (!sign) return {size:original};
  const candidates = [];
  for (const other of neighbors) {
    const fixed = -sign*original/2;
    for (const side of [-1, 1, 0]) {
      const size = side ? sign*(other[axis]+side*other[dimension]/2-fixed) : other[dimension];
      const distance = Math.abs(size-requested);
      if (size < minSize) continue;
      const score = distance*state.viewScale + other.gap*state.viewScale*.02 + (side ? 0 : .5);
      candidates.push({key:other.uid+":"+side,size,score,offset:sign*size/2,equal:!side,
        distance,limit:snapDistance(size)});
    }
  }
  return ParkingArrangement.chooseSnap(candidates,previous) ?? {size:Math.max(minSize, snapToGrid(requested))};
}

/** 赤い線は実際の接合辺を通す。寸法がそろったときは向かい合う2辺を示す。 */
function showObjectGuides(item, u, v) {
  const canvas = elements.canvas;
  canvas.querySelectorAll(".snap-guide").forEach(node => node.remove());
  if (u?.offset == null && v?.offset == null) return;
  const layer = document.createElement("div");
  layer.className = "snap-guide object-guides";
  const origin = document.createElement("div");
  origin.style.left = (item.x + item.width/2) + "px";
  origin.style.top = (item.y + item.height/2) + "px";
  origin.style.transform = "rotate(" + (item.rotation || 0) + "deg)";
  layer.append(origin);
  for (const [match, vertical] of [[u,true],[v,false]]) {
    if (match?.offset == null) continue;
    for (const offset of match.equal ? [match.offset, -match.offset] : [match.offset]) {
      const line = document.createElement("i");
      const length = (vertical ? item.height : item.width) + 160/state.viewScale;
      line.style.width = (vertical ? 1.5/state.viewScale : length) + "px";
      line.style.height = (vertical ? length : 1.5/state.viewScale) + "px";
      line.style[vertical ? "left" : "top"] = offset + "px";
      origin.append(line);
    }
  }
  canvas.append(layer);
}

/**
 * 2つの敷地が辺同士で接しているかを判定する。
 * 強吸着でぴったり接続した敷地を、拡大縮小時の同一グループとして扱う。
 */
function areSiteObjectsConnected(a, b) {
  if (!SITE_OBJECT_TYPES.has(a?.objectType) || !SITE_OBJECT_TYPES.has(b?.objectType)) {
    return false;
  }

  const epsilon = Math.max(0.75, getGridSize() * 0.15);
  const aLeft = Number(a.x) || 0;
  const aTop = Number(a.y) || 0;
  const aRight = aLeft + (Number(a.width) || 0);
  const aBottom = aTop + (Number(a.height) || 0);
  const bLeft = Number(b.x) || 0;
  const bTop = Number(b.y) || 0;
  const bRight = bLeft + (Number(b.width) || 0);
  const bBottom = bTop + (Number(b.height) || 0);

  const verticalOverlap = Math.min(aBottom, bBottom) - Math.max(aTop, bTop);
  const horizontalOverlap = Math.min(aRight, bRight) - Math.max(aLeft, bLeft);

  const touchesVertically =
    verticalOverlap > epsilon
    && (Math.abs(aRight - bLeft) <= epsilon || Math.abs(bRight - aLeft) <= epsilon);

  const touchesHorizontally =
    horizontalOverlap > epsilon
    && (Math.abs(aBottom - bTop) <= epsilon || Math.abs(bBottom - aTop) <= epsilon);

  return touchesVertically || touchesHorizontally;
}

/** 選択した敷地から、辺で連結している敷地を再帰的にすべて取得する。 */
function getConnectedSiteGroup(source, layout = getCurrentLayout()) {
  if (!source || !layout || !SITE_OBJECT_TYPES.has(source.objectType)) {
    return [];
  }

  const sites = (layout.objects ?? []).filter((item) => SITE_OBJECT_TYPES.has(item.objectType));
  const byUid = new Map(sites.map((item) => [item.uid, item]));
  const visited = new Set([source.uid]);
  const queue = [source.uid];

  while (queue.length > 0) {
    const uid = queue.shift();
    const current = byUid.get(uid);
    if (!current) continue;

    sites.forEach((candidate) => {
      if (visited.has(candidate.uid)) return;
      if (areSiteObjectsConnected(current, candidate)) {
        visited.add(candidate.uid);
        queue.push(candidate.uid);
      }
    });
  }

  return [...visited].map((uid) => byUid.get(uid)).filter(Boolean);
}

/** 敷地グループをリサイズ開始時の基準座標から一括で伸縮する。 */
function resizeConnectedSiteGroup(item, layout, newWidth, newHeight) {
  const resize = state.resize;
  const group = resize?.siteGroup;
  if (!resize || !Array.isArray(group) || group.length <= 1) {
    return false;
  }

  const direction = resize.direction;
  const sx = direction.includes("e") ? 1 : direction.includes("w") ? -1 : 0;
  const sy = direction.includes("s") ? 1 : direction.includes("n") ? -1 : 0;

  let scaleX = sx === 0 ? 1 : newWidth / Math.max(1, resize.width);
  let scaleY = sy === 0 ? 1 : newHeight / Math.max(1, resize.height);

  /*
   * グループ内のどの敷地も3px未満にならない倍率へ制限する。
   * これにより小さい敷地を含む場合も図形が消えない。
   */
  if (sx !== 0) {
    const minimumScaleX = Math.max(
      ...group.map((snapshot) => 3 / Math.max(3, snapshot.width)),
    );
    scaleX = Math.max(minimumScaleX, scaleX);
  }
  if (sy !== 0) {
    const minimumScaleY = Math.max(
      ...group.map((snapshot) => 3 / Math.max(3, snapshot.height)),
    );
    scaleY = Math.max(minimumScaleY, scaleY);
  }

  /*
   * 選択敷地の反対側の辺を固定点にする。
   * 例：右ハンドルなら選択敷地の左辺を固定したまま、連結敷地全体を横方向へ伸縮する。
   */
  const anchorX = sx < 0 ? resize.x + resize.width : resize.x;
  const anchorY = sy < 0 ? resize.y + resize.height : resize.y;

  const updated = [];
  group.forEach((snapshot) => {
    const target = layout.objects.find((object) => object.uid === snapshot.uid);
    if (!target) return;

    target.x = sx === 0
      ? snapshot.x
      : anchorX + (snapshot.x - anchorX) * scaleX;
    target.y = sy === 0
      ? snapshot.y
      : anchorY + (snapshot.y - anchorY) * scaleY;
    target.width = Math.max(3, snapshot.width * scaleX);
    target.height = Math.max(3, snapshot.height * scaleY);

    if (snapshot.polygonPoints) {
      target.polygonPoints = snapshot.polygonPoints.map((point) => ({
        x: Math.max(0, Math.min(target.width, Number(point.x) * scaleX)),
        y: Math.max(0, Math.min(target.height, Number(point.y) * scaleY)),
      }));
    }

    updated.push(target);
  });

  if (updated.length === 0) return false;

  /*
   * 左上へはみ出した場合はグループ全体をまとめて戻す。
   * 右下側へ広がった場合はキャンバスを必要な分だけ拡張し、吸着関係を壊さない。
   */
  const minX = Math.min(...updated.map((object) => object.x));
  const minY = Math.min(...updated.map((object) => object.y));
  const shiftX = minX < 0 ? -minX : 0;
  const shiftY = minY < 0 ? -minY : 0;

  if (shiftX || shiftY) {
    updated.forEach((object) => {
      object.x += shiftX;
      object.y += shiftY;
    });
  }

  const maxX = Math.max(...updated.map((object) => object.x + object.width));
  const maxY = Math.max(...updated.map((object) => object.y + object.height));
  layout.canvas.width = Math.min(6000, Math.max(resize.canvasWidth, Math.ceil(maxX + 20)));
  layout.canvas.height = Math.min(6000, Math.max(resize.canvasHeight, Math.ceil(maxY + 20)));

  updated.forEach((object) => {
    object.x = Number(object.x.toFixed(2));
    object.y = Number(object.y.toFixed(2));
    object.width = Number(object.width.toFixed(2));
    object.height = Number(object.height.toFixed(2));

    const node = elements.canvas.querySelector(`[data-uid="${CSS.escape(object.uid)}"]`);
    if (node) {
      node.style.left = `${object.x}px`;
      node.style.top = `${object.y}px`;
      node.style.width = `${object.width}px`;
      node.style.height = `${object.height}px`;
      updatePolygonSvg(node, object);
    }
  });

  const selected = layout.objects.find((object) => object.uid === item.uid);
  if (selected) {
    elements.x.value = Math.round(selected.x);
    elements.y.value = Math.round(selected.y);
    elements.width.value = Math.round(selected.width);
    elements.height.value = Math.round(selected.height);
  }

  return true;
}

/** 吸着位置を示す補助線をキャンバス上へ表示する。 */
function showSnapGuides(guideX, guideY) {
  elements.canvas.querySelectorAll(".snap-guide").forEach((node) => node.remove());
  if (Number.isFinite(guideX)) {
    const line = document.createElement("div");
    line.className = "snap-guide snap-guide--vertical";
    line.style.left = `${guideX}px`;
    elements.canvas.append(line);
  }
  if (Number.isFinite(guideY)) {
    const line = document.createElement("div");
    line.className = "snap-guide snap-guide--horizontal";
    line.style.top = `${guideY}px`;
    elements.canvas.append(line);
  }
}

/** 多角形オブジェクトの頂点配列を保証する。旧データは四角形として扱う。 */
function getPolygonPoints(item) {
  if (!POLYGON_OBJECT_TYPES.has(item?.objectType)) {
    return null;
  }
  if (!Array.isArray(item.polygonPoints) || item.polygonPoints.length < 3) {
    const width = Number(item.width) || OBJECT_DEFAULTS[item.objectType]?.width || 100;
    const height = Number(item.height) || OBJECT_DEFAULTS[item.objectType]?.height || 70;
    item.polygonPoints = [
      { x: 0, y: 0 },
      { x: width, y: 0 },
      { x: width, y: height },
      { x: 0, y: height },
    ];
  }
  return item.polygonPoints;
}

function updatePolygonSvg(node, item) {
  const points = getPolygonPoints(item);
  const polygon = node?.querySelector(".polygon-fill");
  if (!polygon || !points) return;
  polygon.setAttribute("points", points.map((point) => `${point.x},${point.y}`).join(" "));
}

/** 青＝既存頂点、白＋＝新しい頂点を追加するハンドル。 */
function addPolygonHandles(node, item) {
  if (!POLYGON_OBJECT_TYPES.has(item?.objectType)) return;
  const points = getPolygonPoints(item);
  if (!points) return;

  points.forEach((point, index) => {
    const vertex = document.createElement("button");
    vertex.type = "button";
    vertex.className = "polygon-handle polygon-handle--vertex";
    vertex.style.left = `${point.x}px`;
    vertex.style.top = `${point.y}px`;
    vertex.dataset.vertexIndex = String(index);
    vertex.setAttribute("aria-label", `頂点${index + 1}を移動`);
    vertex.addEventListener("pointerdown", startVertexDrag);
    vertex.addEventListener("dblclick", (event) => {
      event.stopPropagation();
      event.preventDefault();
      const selected = getSelectedObject();
      const selectedPoints = getPolygonPoints(selected);
      const vertexIndex = Number(event.currentTarget.dataset.vertexIndex);
      if (!selectedPoints || selectedPoints.length <= 3 || !Number.isInteger(vertexIndex)) return;
      selectedPoints.splice(vertexIndex, 1);
      saveLocal();
      render();
    });
    node.append(vertex);

    const next = points[(index + 1) % points.length];
    const add = document.createElement("button");
    add.type = "button";
    add.className = "polygon-handle polygon-handle--add";
    add.style.left = `${(point.x + next.x) / 2}px`;
    add.style.top = `${(point.y + next.y) / 2}px`;
    add.dataset.edgeIndex = String(index);
    add.textContent = "+";
    add.setAttribute("aria-label", `辺${index + 1}に頂点を追加`);
    add.addEventListener("pointerdown", startVertexDrag);
    node.append(add);
  });
}

function startVertexDrag(event) {
  event.stopPropagation();
  event.preventDefault();
  if (state.editMode !== "reshape" || event.button !== 0) return;

  const node = event.currentTarget.closest(".map-object");
  const item = getCurrentLayout()?.objects.find((object) => object.uid === node?.dataset.uid);
  if (!item || !POLYGON_OBJECT_TYPES.has(item.objectType)) return;
  const points = getPolygonPoints(item);
  if (!points) return;

  const original = structuredClone(points);
  let vertexIndex = Number(event.currentTarget.dataset.vertexIndex);
  if (!Number.isInteger(vertexIndex)) {
    const edgeIndex = Number(event.currentTarget.dataset.edgeIndex);
    if (!Number.isInteger(edgeIndex)) return;
    const next = points[(edgeIndex + 1) % points.length];
    const point = points[edgeIndex];
    vertexIndex = edgeIndex + 1;
    points.splice(vertexIndex, 0, {
      x: (point.x + next.x) / 2,
      y: (point.y + next.y) / 2,
    });
  }

  state.selectedUid = item.uid;
  state.vertexDrag = {
    pointerId: event.pointerId,
    vertexIndex,
    original,
    startClientX: event.clientX,
    startScrollX: elements.canvasScroll.scrollLeft,
    startScrollY: elements.canvasScroll.scrollTop,
    scale: state.viewScale,
    startClientY: event.clientY,
    startPoint: { ...points[vertexIndex] },
    rotation: Number(item.rotation) || 0,
    handle: event.currentTarget,
  };
  event.currentTarget.setPointerCapture(event.pointerId);
}

/** 点Pから線分AB上の最短点を返す。 */
function getClosestPointOnSegment(px, py, ax, ay, bx, by) {
  const dx = bx - ax;
  const dy = by - ay;
  const lengthSquared = dx * dx + dy * dy;
  if (lengthSquared <= Number.EPSILON) {
    return { x: ax, y: ay };
  }
  const t = Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / lengthSquared));
  return {
    x: ax + dx * t,
    y: ay + dy * t,
  };
}

/**
 * 形変更中の頂点を、他の建物・敷地・道路の「現在の実際の輪郭線」へ吸着する。
 * 拡大縮小用の外接矩形・中心線・仮想的なX/Y揃え位置は形変更では使わない。
 * そのため、斜めに形変更した辺にも、その斜め線上へ正確に吸着できる。
 */
function snapReshapeVertex(item, vertexIndex, localX, localY) {
  const layout = getCurrentLayout();
  if (!layout
      || elements.siteSnapStrong?.checked === false
      || !STRUCTURE_SNAP_OBJECT_TYPES.has(item?.objectType)) {
    return null;
  }

  const currentGlobal = objectLocalPointToGlobal(item, localX, localY);
  const threshold = Math.max(
    0,
    RESHAPE_SNAP_SCREEN_DISTANCE / Math.max(0.25, state.viewScale),
  );

  let bestPoint = null;
  let bestScore = Infinity;

  const considerPoint = (candidate, priority = 0) => {
    const distance = Math.hypot(
      candidate.x - currentGlobal.x,
      candidate.y - currentGlobal.y,
    );
    if (distance > threshold) return;

    /*
     * 頂点をわずかに優先しつつ、最も近い実線上の点へ吸着する。
     * priority: 0 = 実頂点 / 1 = 実際の辺上
     */
    const score = distance + priority * threshold * 0.05;
    if (score < bestScore) {
      bestPoint = candidate;
      bestScore = score;
    }
  };

  (layout.objects ?? []).forEach((other) => {
    if (other.uid === item.uid
        || !STRUCTURE_SNAP_OBJECT_TYPES.has(other.objectType)) {
      return;
    }

    /*
     * getPolygonPoints() は形変更後の保存中頂点をそのまま返す。
     * ここから現在の実輪郭線を毎回再計算するため、
     * 元の長方形や拡大縮小ハンドル位置には吸着しない。
     */
    const otherPoints = getPolygonPoints(other);
    if (!otherPoints?.length) return;

    const globalPoints = otherPoints.map((point) =>
      objectLocalPointToGlobal(
        other,
        Number(point.x),
        Number(point.y),
      )
    );

    /* 実際の頂点へ吸着。 */
    globalPoints.forEach((point) => {
      considerPoint(point, 0);
    });

    /* 形変更後の各辺そのものへ、最短点で吸着。 */
    for (let i = 0; i < globalPoints.length; i += 1) {
      const a = globalPoints[i];
      const b = globalPoints[(i + 1) % globalPoints.length];
      const closest = getClosestPointOnSegment(
        currentGlobal.x,
        currentGlobal.y,
        a.x,
        a.y,
        b.x,
        b.y,
      );
      considerPoint(closest, 1);
    }
  });

  if (!bestPoint) return null;

  const local = globalPointToObjectLocal(
    item,
    bestPoint.x,
    bestPoint.y,
  );
  return {
    x: local.x,
    y: local.y,
    guideX: bestPoint.x,
    guideY: bestPoint.y,
  };
}

function moveVertexDrag(event) {
  if (!state.vertexDrag || event.pointerId !== state.vertexDrag.pointerId) return;
  const item = getSelectedObject();
  const points = getPolygonPoints(item);
  const index = state.vertexDrag.vertexIndex;
  if (!item || !points?.[index]) return;

  const dx = (event.clientX - state.vertexDrag.startClientX + (elements.canvasScroll.scrollLeft || 0) - (state.vertexDrag.startScrollX || 0)) / state.vertexDrag.scale;
  const dy = (event.clientY - state.vertexDrag.startClientY + (elements.canvasScroll.scrollTop || 0) - (state.vertexDrag.startScrollY || 0)) / state.vertexDrag.scale;
  const radians = state.vertexDrag.rotation * Math.PI / 180;
  const localDx = dx * Math.cos(radians) + dy * Math.sin(radians);
  const localDy = -dx * Math.sin(radians) + dy * Math.cos(radians);

  let x = state.vertexDrag.startPoint.x + localDx;
  let y = state.vertexDrag.startPoint.y + localDy;

  /*
   * Shiftを押しながら動かした場合は、開始点からの移動量が大きい軸だけを残し、
   * 完全な水平または垂直移動に固定する。
   */
  if (event.shiftKey) {
    if (Math.abs(localDx) >= Math.abs(localDy)) {
      y = state.vertexDrag.startPoint.y;
    } else {
      x = state.vertexDrag.startPoint.x;
    }
  }

  if (elements.snapEnabled?.checked && !event.altKey) {
    /* 頂点は通常オブジェクトより細かい、グリッド間隔の1/2刻みで動かす。 */
    const vertexStep = Math.max(0.05, getGridSize() / 2);
    x = Math.round(x / vertexStep) * vertexStep;
    y = Math.round(y / vertexStep) * vertexStep;
  }

  /*
   * 直角・直線補正：
   * 前後の頂点のX/Yへ近づいたとき、その座標へ吸着する。
   * これにより隣接辺を水平・垂直にし、90°の角を作りやすくする。
   */
  let guideLocalX = null;
  let guideLocalY = null;
  if (elements.orthogonalSnap?.checked && !event.altKey) {
    const previous = points[(index - 1 + points.length) % points.length];
    const next = points[(index + 1) % points.length];
    const threshold = 6 / Math.max(0.25, state.viewScale);

    const xCandidates = [previous.x, next.x];
    const yCandidates = [previous.y, next.y];

    let bestX = null;
    let bestXDistance = Infinity;
    xCandidates.forEach((candidate) => {
      const distance = Math.abs(x - candidate);
      if (distance < bestXDistance && distance <= threshold) {
        bestX = candidate;
        bestXDistance = distance;
      }
    });

    let bestY = null;
    let bestYDistance = Infinity;
    yCandidates.forEach((candidate) => {
      const distance = Math.abs(y - candidate);
      if (distance < bestYDistance && distance <= threshold) {
        bestY = candidate;
        bestYDistance = distance;
      }
    });

    if (bestX !== null) {
      x = bestX;
      guideLocalX = bestX;
    }
    if (bestY !== null) {
      y = bestY;
      guideLocalY = bestY;
    }
  }

  let reshapeGuideX = null;
  let reshapeGuideY = null;
  if (elements.snapEnabled.checked && elements.siteSnapStrong?.checked && !event.altKey) {
    const reshapeSnap = snapReshapeVertex(item, index, x, y);
    if (reshapeSnap) {
      x = reshapeSnap.x;
      y = reshapeSnap.y;
      reshapeGuideX = reshapeSnap.guideX;
      reshapeGuideY = reshapeSnap.guideY;
    }
  }

  const point = points[index];

  /*
   * 形変更では現在のwidth/heightを制限枠として使わない。
   * 吸着した実輪郭線が元の外接矩形より外側でも、その位置をそのまま保持する。
   * ドラッグ終了時に実際の多角形から新しい外接矩形を再計算する。
   */
  point.x = Math.round(x * 10000) / 10000;
  point.y = Math.round(y * 10000) / 10000;

  const node = elements.canvas.querySelector(`[data-uid="${CSS.escape(item.uid)}"]`);
  updatePolygonSvg(node, item);

  if (state.vertexDrag.handle) {
    state.vertexDrag.handle.style.left = `${point.x}px`;
    state.vertexDrag.handle.style.top = `${point.y}px`;
  }

  /*
   * 他オブジェクトへの吸着は回転の有無に関係なくキャンバス座標で表示する。
   * 自図形内の直角補正だけの場合は、従来どおり未回転時にガイドを表示する。
   */
  if (reshapeGuideX !== null || reshapeGuideY !== null) {
    showSnapGuides(reshapeGuideX, reshapeGuideY);
  } else if ((Number(item.rotation) || 0) % 360 === 0) {
    showSnapGuides(
      guideLocalX === null ? null : item.x + guideLocalX,
      guideLocalY === null ? null : item.y + guideLocalY,
    );
  }
}

/**
 * 形変更後の実際の多角形を基準に、オブジェクトのx/y/width/heightを再構築する。
 * 回転中でも画面上の多角形位置が変わらないよう、中心位置を回転座標で補正する。
 */
function normalizePolygonBoundsToActualShape(item) {
  const points = getPolygonPoints(item);
  if (!item || !points?.length) return false;

  const oldWidth = Math.max(0.1, Number(item.width) || 0.1);
  const oldHeight = Math.max(0.1, Number(item.height) || 0.1);
  const minX = Math.min(...points.map((point) => Number(point.x)));
  const maxX = Math.max(...points.map((point) => Number(point.x)));
  const minY = Math.min(...points.map((point) => Number(point.y)));
  const maxY = Math.max(...points.map((point) => Number(point.y)));

  const newWidth = Math.max(0.1, maxX - minX);
  const newHeight = Math.max(0.1, maxY - minY);

  /*
   * ローカル座標の原点を(minX,minY)へ移す。
   * そのままだと回転中心が変わるため、旧中心→新中心のローカル差分を
   * 回転させてグローバル位置へ加算する。
   */
  const localCenterShiftX = minX + newWidth / 2 - oldWidth / 2;
  const localCenterShiftY = minY + newHeight / 2 - oldHeight / 2;
  const radians = (Number(item.rotation) || 0) * Math.PI / 180;
  const globalCenterShiftX =
    localCenterShiftX * Math.cos(radians)
    - localCenterShiftY * Math.sin(radians);
  const globalCenterShiftY =
    localCenterShiftX * Math.sin(radians)
    + localCenterShiftY * Math.cos(radians);

  const oldCenterX = (Number(item.x) || 0) + oldWidth / 2;
  const oldCenterY = (Number(item.y) || 0) + oldHeight / 2;
  const newCenterX = oldCenterX + globalCenterShiftX;
  const newCenterY = oldCenterY + globalCenterShiftY;

  item.polygonPoints = points.map((point) => ({
    x: Math.round((Number(point.x) - minX) * 100) / 100,
    y: Math.round((Number(point.y) - minY) * 100) / 100,
  }));
  item.width = Math.round(newWidth * 100) / 100;
  item.height = Math.round(newHeight * 100) / 100;
  item.x = Math.round((newCenterX - newWidth / 2) * 100) / 100;
  item.y = Math.round((newCenterY - newHeight / 2) * 100) / 100;

  return true;
}

function endVertexDrag(event) {
  if (!state.vertexDrag || event.pointerId !== state.vertexDrag.pointerId) return false;

  const item = getSelectedObject();
  if (event.type === "pointercancel") { cancelMapGesture(); render(); return true; }
  state.vertexDrag = null;
  elements.canvas.querySelectorAll(".snap-guide").forEach((node) => node.remove());

  /*
   * ここで初めて外接矩形を更新する。
   * 形変更中の吸着先は常に実際の輪郭線で、拡大縮小枠は結果として後から追従する。
   */
  if (item && POLYGON_OBJECT_TYPES.has(item.objectType)) {
    normalizePolygonBoundsToActualShape(item);
  }

  syncLinkedRoadSigns(getCurrentLayout());
  syncRoadTrafficControls(getCurrentLayout());
  saveLocal();
  render();
  return true;
}

/** 選択枠の周囲にPowerPoint風の8個のリサイズハンドルを付ける。 */
function addResizeHandles(node, item) {
  ["nw", "n", "ne", "e", "se", "s", "sw", "w"].forEach((direction) => {
    const handle = document.createElement("button");
    handle.type = "button";
    handle.className = `resize-handle resize-handle--${direction}`;
    handle.dataset.resizeDirection = direction;
    handle.setAttribute("aria-label", "サイズ変更");
    handle.addEventListener("pointerdown", startResize);
    node.append(handle);
  });
}

/** リサイズハンドルのドラッグを開始する。 */
function startResize(event) {
  event.stopPropagation();
  event.preventDefault();
  if (event.button !== 0 || !["resize","move"].includes(state.editMode)) {
    return;
  }
  const node = event.currentTarget.closest(".map-object");
  const item = getCurrentLayout()?.objects.find((object) => object.uid === node?.dataset.uid);
  if (!item) {
    return;
  }
  state.selectedUid = item.uid;

  if (isObjectLocked(item)) return;
  const connectedSites =
    SITE_OBJECT_TYPES.has(item.objectType) && document.querySelector("#resize-linked-sites").checked && !event.altKey
      ? getConnectedSiteGroup(item)
      : [];

  state.resize = {
    pointerId: event.pointerId,
    moved: false,
    canvasWidth:getCurrentLayout().canvas.width,
    canvasHeight:getCurrentLayout().canvas.height,
    direction: event.currentTarget.dataset.resizeDirection,
    startClientX: event.clientX,
    startScrollX: elements.canvasScroll.scrollLeft,
    startScrollY: elements.canvasScroll.scrollTop,
    scale: state.viewScale,
    startClientY: event.clientY,
    x: item.x,
    y: item.y,
    width: item.width ?? 34,
    height: item.height ?? 34,
    rotation: Number(item.rotation) || 0,
    polygonPoints: getPolygonPoints(item) ? structuredClone(item.polygonPoints) : null,
    siteGroup: connectedSites.map((site) => ({
      uid: site.uid,
      x: Number(site.x) || 0,
      y: Number(site.y) || 0,
      width: Number(site.width) || 3,
      height: Number(site.height) || 3,
      polygonPoints: getPolygonPoints(site) ? structuredClone(site.polygonPoints) : null,
    })),
  };
  event.currentTarget.setPointerCapture(event.pointerId);
}

/** ハンドル移動量を選択枠のローカル方向へ変換して幅・高さを更新する。 */
function moveResize(event) {
  if (!state.resize || event.pointerId !== state.resize.pointerId) {
    return;
  }
  const item = getSelectedObject();
  const layout = getCurrentLayout();
  if (!item || !layout) {
    return;
  }
  const dx = (event.clientX - state.resize.startClientX + (elements.canvasScroll.scrollLeft || 0) - (state.resize.startScrollX || 0)) / state.resize.scale;
  const dy = (event.clientY - state.resize.startClientY + (elements.canvasScroll.scrollTop || 0) - (state.resize.startScrollY || 0)) / state.resize.scale;
  if (!state.resize.moved && Math.hypot(dx,dy)*state.resize.scale < 3) return;
  state.resize.moved = true;
  const radians = state.resize.rotation * Math.PI / 180;
  const localDx = dx * Math.cos(radians) + dy * Math.sin(radians);
  const localDy = -dx * Math.sin(radians) + dy * Math.cos(radians);
  const direction = state.resize.direction;
  const sx = direction.includes("e") ? 1 : direction.includes("w") ? -1 : 0;
  const sy = direction.includes("s") ? 1 : direction.includes("n") ? -1 : 0;
  const minSize = getMinimumObjectSize(item);
  const requestedWidth = sx === 0 ? state.resize.width : state.resize.width + sx * localDx;
  const requestedHeight = sy === 0 ? state.resize.height : state.resize.height + sy * localDy;
  const align = elements.snapEnabled.checked && !event.altKey;
  const neighbors = align ? nearbyShapes(item, state.resize) : [];
  const u = align ? alignResizeAxis(requestedWidth, state.resize.width, sx, "x", "width", neighbors, minSize, state.resize.snapU)
                  : {size:Math.max(minSize, requestedWidth)};
  const v = align ? alignResizeAxis(requestedHeight, state.resize.height, sy, "y", "height", neighbors, minSize, state.resize.snapV)
                  : {size:Math.max(minSize, requestedHeight)};
  state.resize.snapU = u.key; state.resize.snapV = v.key;
  const newWidth = u.size, newHeight = v.size;

  if (resizeConnectedSiteGroup(item, layout, newWidth, newHeight)) {
    return;
  }

  const actualLocalShiftX = sx === 0 ? 0 : sx * (newWidth - state.resize.width) / 2;
  const actualLocalShiftY = sy === 0 ? 0 : sy * (newHeight - state.resize.height) / 2;
  const globalShiftX = actualLocalShiftX * Math.cos(radians) - actualLocalShiftY * Math.sin(radians);
  const globalShiftY = actualLocalShiftX * Math.sin(radians) + actualLocalShiftY * Math.cos(radians);
  const oldCenterX = state.resize.x + state.resize.width / 2;
  const oldCenterY = state.resize.y + state.resize.height / 2;

  item.width = newWidth;
  item.height = newHeight;
  if (state.resize.polygonPoints) {
    const scaleX = state.resize.width > 0 ? newWidth / state.resize.width : 1;
    const scaleY = state.resize.height > 0 ? newHeight / state.resize.height : 1;
    item.polygonPoints = state.resize.polygonPoints.map((point) => ({
      x: Math.max(0, Math.min(newWidth, point.x * scaleX)),
      y: Math.max(0, Math.min(newHeight, point.y * scaleY)),
    }));
  }
  Object.assign(item, clampObjectPosition(item,
    oldCenterX + globalShiftX - newWidth / 2, oldCenterY + globalShiftY - newHeight / 2, layout));

  showObjectGuides(item, u, v);
  const meters = getLayoutScale(layout);
  document.querySelector("#width-meters").value = (newWidth*meters).toFixed(2);
  document.querySelector("#height-meters").value = (newHeight*meters).toFixed(2);
  const readout = document.querySelector("#size-readout");
  readout.hidden = false;
  readout.textContent = (newWidth*meters).toFixed(2) + " × " + (newHeight*meters).toFixed(2) + " m";
  readout.style.left = Math.max(4, Math.min(event.clientX + 16, window.innerWidth - readout.offsetWidth - 8)) + "px";
  readout.style.top = Math.max(4, event.clientY - 44) + "px";
  const node = elements.canvas.querySelector(`[data-uid="${CSS.escape(item.uid)}"]`);
  if (node) {
    node.style.left = `${item.x}px`;
    node.style.top = `${item.y}px`;
    node.style.width = `${item.width}px`;
    node.style.height = `${item.height}px`;
    mapDisplay.applyTypography(node,item,1,item.objectType === "building" ? getBuildingLabelFontSize(item) : undefined);
  }
  elements.x.value = String(Math.round(item.x * 100) / 100);
  elements.y.value = String(Math.round(item.y * 100) / 100);
  elements.width.value = String(Math.round(item.width * 100) / 100);
  elements.height.value = String(Math.round(item.height * 100) / 100);
}

/** リサイズ終了時に変更結果を保存する。 */
function endResize(event) {
  if (!state.resize || event.pointerId !== state.resize.pointerId) {
    return false;
  }
  const resize = state.resize;
  if (event.type === "pointercancel") { cancelMapGesture(); render(); return true; }
  state.resize = null;
  if (!resize.moved) { render(); return true; }
  syncLinkedRoadSigns(getCurrentLayout());
  syncRoadTrafficControls(getCurrentLayout());
  saveLocal();
  render();
  return true;
}

/** 2つの枠の4軸へ投影して、白線だけの共有と面の重なりを区別する。 */
function parkingOverlap(a, b) {
  const dx = b.x + b.width/2 - a.x - a.width/2;
  const dy = b.y + b.height/2 - a.y - a.height/2;
  const angles = [a,b].map(o => (o.rotation || 0)*Math.PI/180);
  const radius = (o, angle) => (Math.abs(Math.cos(angle))*o.width + Math.abs(Math.sin(angle))*o.height)/2;
  for (const base of angles) {
    for (const axis of [base, base + Math.PI/2]) {
      const distance = Math.abs(dx*Math.cos(axis) + dy*Math.sin(axis));
      if (distance >= radius(a, angles[0]-axis) + radius(b, angles[1]-axis) - .0001) return false;
    }
  }
  return true;
}

function parkingExtents(item, rotation) {
  const angle = rotation*Math.PI/180;
  const c = Math.abs(Math.cos(angle)), s = Math.abs(Math.sin(angle));
  return {rx:(c*item.width + s*item.height)/2, ry:(s*item.width + c*item.height)/2};
}

function placeBeside(source, copy, layout, directions) {
  const angle = (source.rotation || 0)*Math.PI/180;
  const cos = Math.cos(angle), sin = Math.sin(angle);
  const across = (source.width + copy.width)/2, along = (source.height + copy.height)/2;
  const head = (copy.height - source.height)/2;
  const {rx, ry} = parkingExtents(copy, source.rotation || 0);
  const steps = {right:[across, head], left:[-across, head], down:[0, along], up:[0, -along]};
  for (const direction of directions) {
    const [u,v] = steps[direction];
    const cx = source.x + source.width/2 + u*cos - v*sin;
    const cy = source.y + source.height/2 + u*sin + v*cos;
    if (cx < rx-1e-7 || cy < ry-1e-7 || cx+rx > layout.canvas.width+1e-7 || cy+ry > layout.canvas.height+1e-7) continue;
    const candidate = {...copy, x:cx-copy.width/2, y:cy-copy.height/2, rotation:source.rotation || 0};
    if (layout.objects.some(o => o.objectType === "parkingSpace" && parkingOverlap(candidate,o))) continue;
    Object.assign(copy, candidate);
    return true;
  }
  return false;
}

function reportPlacement(blocked) {
  const message = document.querySelector("#placement-message");
  message.textContent = blocked ? "ほかの駐車枠か図面の端に当たるため、配置を止めました。別の方向か枠を選んでください。" : "";
}

/** 方向は選択した駐車枠の向きを基準にする。途中に既存枠があればそこで止める。 */
function createAdjacentSpaces(direction, count = Number(elements.adjacentCount.value) || 1) {
  let source = getSelectedObject();
  const layout = getCurrentLayout();
  if (!layout || source?.objectType !== "parkingSpace" || isObjectLocked(source)) return;
  const directions = direction ? [direction] : ["right","left","down","up"];
  const requested = Math.min(50, Math.max(1, Math.floor(count)));
  let added = 0;
  for (; added < requested; added++) {
    const copy = structuredClone(source);
    if (!placeBeside(source, copy, layout, directions)) break;
    copy.uid = createUid("parkingSpace");
    delete copy.spaceNumber;
    assignParkingSpaceNumber(copy, layout);
    layout.objects.push(copy);
    source = copy;
  }
  if (added) {
    state.selectedUid = source.uid;
    saveLocal();
    render();
    elements.canvas.querySelector(".map-object.selected")?.scrollIntoView({block:"nearest",inline:"nearest"});
  }
  reportPlacement(added < requested);
}

/** 選択オブジェクトを90度単位で回転する。 */
function rotateSelected(delta) {
  const item = getSelectedObject();
  const layout = getCurrentLayout();
  if (!item || !layout || isObjectLocked(item)) {
    return;
  }
  item.rotation = ((Number(item.rotation) || 0) + delta + 360) % 360;

  if (item.objectType === "roadSign") {
    attachRoadSignToSurface(item, layout);
  }
  if (ROAD_SURFACE_TYPES.has(item.objectType)) {
    syncLinkedRoadSigns(layout);
  }
  syncRoadTrafficControls(layout);
  saveLocal();
  render();
}

/** 全オブジェクトの相対配置を保ったまま、配置データ自体を一括拡大・縮小する。 */
function scaleEntireLayout() {
  const layout = getCurrentLayout();
  const objects = layout?.objects ?? [];
  const percentInput = document.querySelector("#layout-scale-percent");
  const requestedFactor = Math.max(0.25, Math.min(4, (Number(percentInput?.value) || 100) / 100));
  if (!layout || objects.length === 0 || Math.abs(requestedFactor - 1) < 0.0001) {
    return;
  }

  const minX = Math.min(...objects.map((item) => Number(item.x) || 0));
  const minY = Math.min(...objects.map((item) => Number(item.y) || 0));
  const maxX = Math.max(...objects.map((item) => (Number(item.x) || 0) + (Number(item.width) || 0)));
  const maxY = Math.max(...objects.map((item) => (Number(item.y) || 0) + (Number(item.height) || 0)));
  const centerX = (minX + maxX) / 2;
  const centerY = (minY + maxY) / 2;
  const factor = Math.max(0.25, Math.min(
    requestedFactor,
    5900 / Math.max(1, maxX - minX),
    5900 / Math.max(1, maxY - minY),
  ));

  objects.forEach((item) => {
    item.x = Math.round((centerX + ((Number(item.x) || 0) - centerX) * factor) * 100) / 100;
    item.y = Math.round((centerY + ((Number(item.y) || 0) - centerY) * factor) * 100) / 100;
    const minimumSize = getMinimumObjectSize(item);
    item.width = Math.max(minimumSize, Math.round((Number(item.width) || minimumSize) * factor * 100) / 100);
    item.height = Math.max(minimumSize, Math.round((Number(item.height) || minimumSize) * factor * 100) / 100);
    if (Array.isArray(item.polygonPoints)) {
      item.polygonPoints = item.polygonPoints.map((point) => ({
        x: Number((Number(point.x) * factor).toFixed(2)),
        y: Number((Number(point.y) * factor).toFixed(2)),
      }));
    }
  });

  const nextMinX = Math.min(...objects.map((item) => item.x));
  const nextMinY = Math.min(...objects.map((item) => item.y));
  const shiftX = nextMinX < 0 ? -nextMinX : 0;
  const shiftY = nextMinY < 0 ? -nextMinY : 0;
  if (shiftX || shiftY) {
    objects.forEach((item) => {
      item.x += shiftX;
      item.y += shiftY;
    });
  }

  const contentMaxX = Math.max(...objects.map((item) => item.x + item.width));
  const contentMaxY = Math.max(...objects.map((item) => item.y + item.height));
  layout.canvas.width = Math.min(6000, Math.max(layout.canvas.width, Math.ceil(contentMaxX + 50)));
  layout.canvas.height = Math.min(6000, Math.max(layout.canvas.height, Math.ceil(contentMaxY + 50)));
  percentInput.value = "100";
  syncLinkedRoadSigns(layout);
  syncRoadTrafficControls(layout);
  saveLocal();
  render();
}

/** キャンバス座標を回転済みオブジェクトのローカル座標へ変換する。 */
function globalPointToObjectLocal(item, globalX, globalY) {
  const width = Math.max(1, Number(item.width) || 1);
  const height = Math.max(1, Number(item.height) || 1);
  const centerX = (Number(item.x) || 0) + width / 2;
  const centerY = (Number(item.y) || 0) + height / 2;
  const dx = globalX - centerX;
  const dy = globalY - centerY;
  const radians = -(Number(item.rotation) || 0) * Math.PI / 180;
  return {
    x: dx * Math.cos(radians) - dy * Math.sin(radians) + width / 2,
    y: dx * Math.sin(radians) + dy * Math.cos(radians) + height / 2,
  };
}

/** オブジェクトのローカル座標をキャンバス座標へ戻す。 */
function objectLocalPointToGlobal(item, localX, localY) {
  const width = Math.max(1, Number(item.width) || 1);
  const height = Math.max(1, Number(item.height) || 1);
  const centerX = (Number(item.x) || 0) + width / 2;
  const centerY = (Number(item.y) || 0) + height / 2;
  const dx = localX - width / 2;
  const dy = localY - height / 2;
  const radians = (Number(item.rotation) || 0) * Math.PI / 180;
  return {
    x: centerX + dx * Math.cos(radians) - dy * Math.sin(radians),
    y: centerY + dx * Math.sin(radians) + dy * Math.cos(radians),
  };
}

/** 点が多角形内に含まれるかを奇偶則で判定する。 */
function isPointInsidePolygon(points, x, y) {
  let inside = false;
  for (let i = 0, j = points.length - 1; i < points.length; j = i, i += 1) {
    const xi = Number(points[i].x);
    const yi = Number(points[i].y);
    const xj = Number(points[j].x);
    const yj = Number(points[j].y);
    const intersects =
      ((yi > y) !== (yj > y))
      && (x < (xj - xi) * (y - yi) / ((yj - yi) || Number.EPSILON) + xi);
    if (intersects) inside = !inside;
  }
  return inside;
}

/** 指定キャンバス座標を含む道路面を取得する。重なった場合は面積が小さい道路を優先する。 */
function findRoadSurfaceAtPoint(layout, x, y) {
  const candidates = (layout?.objects ?? [])
    .filter((item) => ROAD_SURFACE_TYPES.has(item.objectType))
    .filter((item) => {
      const local = globalPointToObjectLocal(item, x, y);
      return isPointInsidePolygon(getPolygonPoints(item), local.x, local.y);
    })
    .sort((a, b) => (Number(a.width) || 0) * (Number(a.height) || 0)
      - (Number(b.width) || 0) * (Number(b.height) || 0));
  return candidates[0] ?? null;
}

/**
 * 一時停止・進入禁止などを道路上に置いたとき、その道路へ相対位置で関連付ける。
 * 道路を後から移動・変形しても標識が追従できる。
 */
function attachRoadSignToSurface(sign, layout) {
  if (sign?.objectType !== "roadSign" || !layout) return false;

  const centerX = (Number(sign.x) || 0) + (Number(sign.width) || 48) / 2;
  const centerY = (Number(sign.y) || 0) + (Number(sign.height) || 58) / 2;
  const road = findRoadSurfaceAtPoint(layout, centerX, centerY);

  if (!road) {
    delete sign.linkedRoadUid;
    delete sign.roadAnchorX;
    delete sign.roadAnchorY;
    delete sign.roadRotationOffset;
    return false;
  }

  const local = globalPointToObjectLocal(road, centerX, centerY);
  sign.linkedRoadUid = road.uid;
  sign.roadAnchorX = Math.max(0, Math.min(1, local.x / Math.max(1, Number(road.width) || 1)));
  sign.roadAnchorY = Math.max(0, Math.min(1, local.y / Math.max(1, Number(road.height) || 1)));
  sign.roadRotationOffset = (
    (Number(sign.rotation) || 0) - (Number(road.rotation) || 0) + 540
  ) % 360 - 180;

  /* 旧式の国道・県道標識を道路上へ置いた場合も道路側へ情報を引き継ぐ。 */
  if (sign.signType === "nationalRoute" && road.objectType === "nationalRoad") {
    road.routeNumber = sign.routeNumber ?? road.routeNumber ?? "";
  }
  if (sign.signType === "prefecturalRoute" && road.objectType === "prefecturalRoad") {
    road.routeNumber = sign.routeNumber ?? road.routeNumber ?? "";
    road.prefectureName = sign.prefectureName ?? road.prefectureName ?? "";
  }
  return true;
}

/** 道路へ関連付け済みの標識位置を道路の現在形状へ追従させる。 */
function syncLinkedRoadSigns(layout) {
  const roads = new Map(
    (layout?.objects ?? [])
      .filter((item) => ROAD_SURFACE_TYPES.has(item.objectType))
      .map((item) => [item.uid, item]),
  );

  (layout?.objects ?? []).forEach((sign) => {
    if (sign.objectType !== "roadSign" || !sign.linkedRoadUid) return;
    const road = roads.get(sign.linkedRoadUid);
    if (!road) {
      delete sign.linkedRoadUid;
      delete sign.roadAnchorX;
      delete sign.roadAnchorY;
      delete sign.roadRotationOffset;
      return;
    }

    const localX = (Number(sign.roadAnchorX) || 0) * Math.max(1, Number(road.width) || 1);
    const localY = (Number(sign.roadAnchorY) || 0) * Math.max(1, Number(road.height) || 1);
    const global = objectLocalPointToGlobal(road, localX, localY);
    sign.x = Math.round((global.x - (Number(sign.width) || 48) / 2) * 100) / 100;
    sign.y = Math.round((global.y - (Number(sign.height) || 58) / 2) * 100) / 100;

    if (!Number.isFinite(Number(sign.roadRotationOffset))) {
      sign.roadRotationOffset = (
        (Number(sign.rotation) || 0) - (Number(road.rotation) || 0) + 540
      ) % 360 - 180;
    }
    sign.rotation = (
      (Number(road.rotation) || 0) + Number(sign.roadRotationOffset) + 360
    ) % 360;
  });
}

/** 道路データへ、道路上に置かれた規制標識の情報を自動反映する。 */
function syncRoadTrafficControls(layout) {
  const roads = new Map();
  (layout?.objects ?? []).forEach((item) => {
    if (!ROAD_SURFACE_TYPES.has(item.objectType)) return;
    delete item.trafficControls;
    roads.set(item.uid, item);
  });

  (layout?.objects ?? []).forEach((sign) => {
    if (sign.objectType !== "roadSign" || !sign.linkedRoadUid) return;
    const road = roads.get(sign.linkedRoadUid);
    if (!road) return;

    road.trafficControls ??= {
      stopSignUids: [],
      noEntrySignUids: [],
    };

    if (sign.signType === "stop") {
      road.trafficControls.hasStop = true;
      road.trafficControls.stopSignUids.push(sign.uid);
    }
    if (sign.signType === "noEntry") {
      road.trafficControls.noEntry = true;
      road.trafficControls.noEntrySignUids.push(sign.uid);
    }
  });
}

/** 国道・県道オブジェクト内へ路線標識を自動表示する。 */
function appendEmbeddedRouteShield(node, item) { mapDisplay.appendRoute(node, item, getCurrentLayout()); }

/**
 * 道路面へ、保存データから分かる交通情報を簡潔に描画する。
 * 一時停止は、警察庁の交通規制基準に合わせて停止線と「止まれ」を組み合わせる。
 * 車両進入禁止は道路標識で示すため、誤解を避けて路面記号は自動生成しない。
 */
function appendRoadSurfaceMarkings(node, item, layout) { mapDisplay.appendSurface(node, item, layout); }

/** 道路標識の保存属性から、国道・県道・規制標識の図形を生成する。 */
function appendRoadSignFace(node, item) { mapDisplay.appendSign(node, item); }

/* =========================================================
   描画・選択・ドラッグ
   ========================================================= */

/** 写真風駐車枠を、欠けにくいSVGの連続3辺線として描画する。 */
function appendPhotoParkingMarking(node) { mapDisplay.appendPhoto(node); }

/** 背景と全オブジェクトを現在の編集状態から描画する。 */
function render() {
  reportPlacement(false);
  document.querySelector("#size-readout").hidden = true;
  if (!state.facilityId) { elements.canvas.replaceChildren(); elements.canvas.classList.remove("has-photo", "has-selection", "has-editable-selection"); return; }
  const layout = ensureLayout(state.facilityId);
  initializePhotoScale(layout);
  elements.canvas.classList.toggle("has-photo", Boolean(layout.background && GSI_PHOTO_SOURCES[layout.background.type]));
  elements.canvas.style.width = `${layout.canvas.width}px`;
  elements.canvas.style.height = `${layout.canvas.height}px`;
  elements.canvasWidth.value = layout.canvas.width;
  elements.canvasHeight.value = layout.canvas.height;
  elements.canvasScale.value = layout.canvas.scaleMetersPerPixel ?? SCHEMATIC_METERS_PER_PIXEL;
  updateBackgroundControls(layout);
  syncLinkedRoadSigns(layout);
  syncRoadTrafficControls(layout);
  elements.canvas.replaceChildren();
  elements.canvas.classList.toggle("has-selection", Boolean(state.selectedUid));
  elements.canvas.classList.toggle("has-editable-selection", canEditSelectionInCurrentMode());
  updateEditModeUi();
  elements.canvas.classList.toggle("base-layers-locked", elements.baseLayerLock?.checked === true);
  updateGridAppearance();
  renderBackground(layout);
  applyViewScale(state.viewScale);

  layout.objects.forEach((item) => {
    const node = document.createElement("div");
    node.className = "map-object";
    node.dataset.uid = item.uid;
    node.dataset.objectType = item.objectType;

    if (BASE_LAYER_OBJECT_TYPES.has(item.objectType)) {
      node.classList.add("base-layer-object");
      if (elements.baseLayerLock?.checked !== false) {
        node.classList.add("is-layer-locked");
      }
    }

    if (POLYGON_OBJECT_TYPES.has(item.objectType)) {
      node.classList.add("polygon-object");
      const points = getPolygonPoints(item);
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.classList.add("polygon-shape");
      svg.setAttribute("viewBox", `0 0 ${item.width} ${item.height}`);
      svg.setAttribute("preserveAspectRatio", "none");
      const polygon = document.createElementNS("http://www.w3.org/2000/svg", "polygon");
      polygon.classList.add("polygon-fill");
      polygon.setAttribute("points", points.map((point) => `${point.x},${point.y}`).join(" "));
      svg.append(polygon);
      node.append(svg);
    }

    if (item.objectType === "road") node.dataset.trafficDirection = item.trafficDirection ?? "twoWay";
    if (item.objectType === "parkingEntrance") node.dataset.accessType = item.accessType ?? "both";
    if (item.objectType === "roadSign") appendRoadSignFace(node, item);
    if (item.objectType === "pavementMarking") mapDisplay.appendPavement(node,item);
    if (item.objectType === "noEntry") mapDisplay.appendSign(node, {...item, signType:"noEntry"});
    mapDisplay.applyTypography(node,item,1,item.objectType === "building" ? getBuildingLabelFontSize(item) : undefined);
    if (["buildingEntrance","parkingEntrance"].includes(item.objectType)) mapDisplay.appendEntrance(node,item);
    if (["nationalRoad", "prefecturalRoad"].includes(item.objectType)) {
      appendEmbeddedRouteShield(node, item);
    }
    if (ROAD_SURFACE_TYPES.has(item.objectType)) {
      appendRoadSurfaceMarkings(node, item, layout);
    }
    if (item.objectType === "building") {
      node.style.setProperty("--building-label-font-size", `${getBuildingLabelFontSize(item)}px`);
    }
    if (item.objectType === "parkingSpace") {
      node.dataset.spaceType = item.spaceType ?? "standard";
      node.dataset.markingStyle = item.markingStyle ?? "photoStall";
      node.style.setProperty("--space-line-color", item.markingColor ?? "#ffffff");
      const parkingLineWidth = Math.max(0.2, Number(item.markingWidth) || 0.35);
      node.style.setProperty("--space-line-width", `${parkingLineWidth}px`);
      node.style.setProperty("--space-screen-line-width", `${parkingLineWidth}px`);
      node.style.setProperty("--space-counter-rotation", `${-(Number(item.rotation) || 0)}deg`);

      mapDisplay.appendParking(node,item);

      mapDisplay.appendType(node,item);
      const displayNumber = [mapDisplay.displayGroupName(item),mapDisplay.spaceNumber(item)].filter(Boolean).join("\n");
      mapDisplay.applyTypography(node,item);
      if (displayNumber) {
        const numberMark = document.createElement("span");
        numberMark.className = "space-number-mark";
        numberMark.textContent = displayNumber;
        node.append(numberMark);
      }
    }

    node.dataset.smallEditing=String(Math.min(item.width,item.height)*state.viewScale<32);
    node.style.left = `${item.x}px`;
    node.style.top = `${item.y}px`;
    node.style.width = `${item.width ?? 34}px`;
    node.style.height = `${item.height ?? 34}px`;
    node.style.transform = `rotate(${item.rotation ?? 0}deg)`;
    node.classList.toggle("selected", item.uid === state.selectedUid);

    const label = document.createElement("span");
    label.className = "object-label";
    label.textContent = mapDisplay.displayName(item) || item.uid;
    label.title = mapDisplay.displayName(item) || item.uid;
    const graphical = ["pavementMarking","parkingSpace","roadSign","noEntry","crosswalk","stopLine","speedBump","buildingEntrance","parkingEntrance"].includes(item.objectType)
      || (item.objectType === "road" && item.trafficDirection === "oneWay")
      || (["nationalRoad","prefecturalRoad"].includes(item.objectType) && item.routeNumber);
    if (!graphical) node.append(label);
    node.setAttribute("aria-label", item.objectType === "parkingSpace" ? mapDisplay.spaceName(item) : item.name || item.uid);
    node.title = item.objectType === "parkingSpace" ? mapDisplay.spaceName(item) : item.name || item.uid;

    if (item.uid === state.selectedUid && !isObjectLocked(item)) {
      if (["resize","move"].includes(state.editMode)) {
        addResizeHandles(node, item);
      } else if (state.editMode === "reshape" && POLYGON_OBJECT_TYPES.has(item.objectType)) {
        addPolygonHandles(node, item);
      }
    }

    node.addEventListener("pointerdown", startDrag);
    node.addEventListener("click", (event) => {
      event.stopPropagation();
      selectObject(item.uid);
    });
    elements.canvas.append(node);
  });
  updateSettings();
  window.ParkingEditor?.refresh();
}

/** 指定UIDのオブジェクトを選択状態にする。 */
function selectObject(uid) {
  state.selectedUid = uid;
  render();
}

/** ポインター操作開始時の座標を記録し、ドラッグ移動を開始する。 */
function startDrag(event) {
  if (event.target.closest(".resize-handle, .polygon-handle") || event.button !== 0) {
    return;
  }
  const item = getCurrentLayout().objects.find((object) => object.uid === event.currentTarget.dataset.uid);
  if (!item) {
    return;
  }
  if (isObjectLocked(item)) {
    state.selectedUid = item.uid;
    render();
    return;
  }
  if (state.editMode !== "move") {
    state.selectedUid = item.uid;
    return;
  }
  state.selectedUid = item.uid;
  state.drag = {
    pointerId: event.pointerId,
    startClientX: event.clientX,
    startScrollX: elements.canvasScroll.scrollLeft,
    startScrollY: elements.canvasScroll.scrollTop,
    scale: state.viewScale,
    startClientY: event.clientY,
    startX: item.x,
    startY: item.y,
    moved: false,
  };
  elements.canvas.focus({preventScroll:true});
  event.currentTarget.setPointerCapture(event.pointerId);
  event.preventDefault();
  elements.canvas.querySelectorAll(".map-object").forEach((node) => {
    node.classList.toggle("selected", node.dataset.uid === item.uid);
  });
  updateSettings();
}

/** ドラッグ中のポインター移動量からオブジェクト座標を更新する。 */
function moveDrag(event) {
  if (!state.drag || event.pointerId !== state.drag.pointerId) {
    return;
  }
  const item = getSelectedObject();
  const layout = getCurrentLayout();
  if (!item || !layout) {
    return;
  }
  const rawX = state.drag.startX
    + (event.clientX - state.drag.startClientX + (elements.canvasScroll.scrollLeft || 0) - (state.drag.startScrollX || 0)) / state.drag.scale;
  const rawY = state.drag.startY
    + (event.clientY - state.drag.startClientY + (elements.canvasScroll.scrollTop || 0) - (state.drag.startScrollY || 0)) / state.drag.scale;
  if (!state.drag.moved && Math.hypot(rawX-state.drag.startX,rawY-state.drag.startY)*state.drag.scale < 3) return;
  state.drag.moved = true;
  if (event.altKey || !elements.snapEnabled.checked) { state.drag.snapU = state.drag.snapV = null; }
  const initialPosition = clampObjectPosition(item, rawX, rawY, layout);
  const snapped = event.altKey ? initialPosition : snapObjectPosition(item, initialPosition.x, initialPosition.y);
  const finalPosition = clampObjectPosition(item, snapped.x, snapped.y, layout);
  item.x = finalPosition.x;
  item.y = finalPosition.y;
  showObjectGuides(item, snapped.u, snapped.v);
  const node = elements.canvas.querySelector(`[data-uid="${CSS.escape(item.uid)}"]`);
  if (node) {
    node.style.left = `${item.x}px`;
    node.style.top = `${item.y}px`;
  }
  if (item.objectType === "parkingLot") {
    updateGridAppearance();
  }
  elements.x.value = item.x;
  elements.y.value = item.y;
}

/** ドラッグ操作を終了し、更新後の位置を端末内とクラウド同期対象へ保存する。 */
function endDrag(event) {
  if (!state.drag || event.pointerId !== state.drag.pointerId) {
    return;
  }
  const item = getSelectedObject();
  const layout = getCurrentLayout();
  const drag = state.drag;
  if (event.type === "pointercancel") { cancelMapGesture(); render(); return; }
  state.drag = null;
  if (!drag.moved) { render(); return; }
  elements.canvas.querySelectorAll(".snap-guide").forEach((node) => node.remove());

  if (item?.objectType === "roadSign") {
    attachRoadSignToSurface(item, layout);
  }
  syncLinkedRoadSigns(layout);
  syncRoadTrafficControls(layout);
  saveLocal();
  render();
}

/* =========================================================
   右側設定パネル
   ========================================================= */

/** 保存済みレイアウトを優先して、現在の施設の目的店舗を取得する。 */
function getAdminDestinations() {
  const saved=getCurrentLayout()?.destinations;
  return Array.isArray(saved)?saved:(getCurrentFacilityRecord()?.destinations || []);
}

/** 目的店舗の入口IDを、区画設定の候補として表示する。 */
function updateBuildingIdOptions() {
  const destinations = getAdminDestinations();

  elements.buildingIdOptions?.replaceChildren();
  destinations.forEach((destination) => {
    const option = document.createElement("option");
    option.value = destination.buildingId;
    option.label = destination.name;
    elements.buildingIdOptions?.append(option);
  });

  const populateSelect = (select, emptyLabel) => {
    if (!select) return;
    const previousValue = select.value;
    select.replaceChildren(new Option(emptyLabel, ""));
    destinations.forEach((destination) => {
      select.add(new Option(destination.name, destination.buildingId));
    });
    if ([...select.options].some((option) => option.value === previousValue)) {
      select.value = previousValue;
    }
  };
  populateSelect(elements.destinationBuildingSelect, "汎用建物");
  populateSelect(elements.buildingDestination, "任意の建物");

  if (elements.buildingIdHelp) {
    elements.buildingIdHelp.textContent = destinations.length > 0
      ? `この敷地の目的店舗：${destinations.map((item) => `${item.name} = ${item.buildingId}`).join(" / ")}`
      : "単独施設では任意の建物IDを使用できます。";
  }
}

function updateSettings() {
  updateBuildingIdOptions();
  const item = getSelectedObject();
  elements.emptySettings.hidden = Boolean(item);
  elements.form.hidden = !item;
  document.querySelector(".adjacent-generator").hidden = item?.objectType !== "parkingSpace";
  if (!item) {
    return;
  }
  elements.uid.value = item.uid;
  elements.type.value = item.objectType;
  elements.name.value = item.name ?? "";
  elements.x.value = item.x ?? 0;
  elements.y.value = item.y ?? 0;
  elements.rotation.value = item.rotation ?? 0;
  elements.width.value = item.width ?? 34;
  elements.height.value = item.height ?? 34;
  elements.widthField.hidden = false;
  elements.heightField.hidden = false;

  elements.roadSettings.hidden = item.objectType !== "road";
  if (item.objectType === "road") {
    elements.roadDirection.value = item.trafficDirection ?? "twoWay";
  }

  elements.buildingSettings.hidden = item.objectType !== "building";
  if (item.objectType === "building") {
    elements.buildingObjectId.value = item.buildingId ?? "";
    elements.buildingDestination.value = [...elements.buildingDestination.options]
      .some((option) => option.value === (item.buildingId ?? ""))
      ? (item.buildingId ?? "")
      : "";
    elements.buildingLabelAutoScale.checked = item.labelAutoScale !== false;
    const labelFontSize = getBuildingLabelFontSize(item);
    elements.buildingLabelFontSize.value = String(labelFontSize);
    elements.buildingLabelFontSize.disabled = elements.buildingLabelAutoScale.checked;
    elements.buildingLabelFontSizeOutput.value = `${labelFontSize}px`;
    elements.buildingLabelFontSizeOutput.textContent = `${labelFontSize}px`;
  }

  const isRouteRoad = ["nationalRoad", "prefecturalRoad"].includes(item.objectType);
  elements.roadSignSettings.hidden = item.objectType !== "roadSign" && !isRouteRoad;
  elements.roadSignType.disabled = isRouteRoad;

  if (isRouteRoad) {
    elements.roadSignType.value = item.objectType === "nationalRoad" ? "nationalRoute" : "prefecturalRoute";
    elements.roadSignRouteNumber.value = item.routeNumber ?? "";
    elements.roadSignPrefecture.value = item.prefectureName ?? getCurrentFacilityRecord()?.prefecture ?? "";
    elements.routeNumberField.hidden = false;
    elements.routePrefectureField.hidden = item.objectType !== "prefecturalRoad";
    if (elements.roadSignHelp) {
      elements.roadSignHelp.textContent =
        "路線番号を入力すると、この道路の中央へ国道・県道標識を自動表示します。別の標識オブジェクトを置く必要はありません。";
    }
  } else if (item.objectType === "roadSign") {
    elements.roadSignType.value = item.signType ?? "nationalRoute";
    elements.roadSignRouteNumber.value = item.routeNumber ?? "";
    elements.roadSignPrefecture.value = item.prefectureName ?? getCurrentFacilityRecord()?.prefecture ?? "";
    elements.routeNumberField.hidden = !["nationalRoute", "prefecturalRoute"].includes(elements.roadSignType.value);
    elements.routePrefectureField.hidden = elements.roadSignType.value !== "prefecturalRoute";
    if (elements.roadSignHelp) {
      elements.roadSignHelp.textContent =
        item.linkedRoadUid
          ? `この標識は道路 ${item.linkedRoadUid} に関連付け済みです。道路を動かしても追従します。`
          : "一時停止・進入禁止は道路面の上へ移動すると、その道路に自動で関連付けます。";
    }
  } else if (elements.roadSignHelp) {
    elements.roadSignHelp.textContent =
      "一時停止・進入禁止は道路上へ置くと自動で関連付けます。国道・県道を選択した場合は路線番号を道路内へ自動表示します。";
  }

  elements.parkingEntranceSettings.hidden = item.objectType !== "parkingEntrance";
  if (item.objectType === "parkingEntrance") {
    elements.parkingAccessType.value = item.accessType ?? "both";
  }

  elements.parkingSpaceSettings.hidden = item.objectType !== "parkingSpace";
  if (item.objectType === "parkingSpace") {
    elements.spaceNumber.value = mapDisplay.spaceNumber(item);
    elements.spaceGroup.value = item.spaceGroup ?? "";
    elements.spaceGroupKind.value = item.spaceGroupKind === "area" ? "area" : "row";
    elements.spacePreview.textContent = mapDisplay.spaceName(item);
    elements.spaceNumberError.textContent = "";
    elements.spaceNumber.setCustomValidity?.("");
    elements.spaceType.value = item.spaceType ?? "standard";
    elements.spaceStatus.value = item.status ?? "available";
    elements.spaceMarkingStyle.value = item.markingStyle ?? "photoStall";
    elements.spaceMarkingColor.value = item.markingColor ?? "#ffffff";
    elements.spaceMarkingWidth.value = String(Math.max(0.2, Number(item.markingWidth) || 0.35));
    elements.spaceMarkingWidthOutput.value = `${elements.spaceMarkingWidth.value}px`;
    elements.spaceMarkingWidthOutput.textContent = `${elements.spaceMarkingWidth.value}px`;
  }

  elements.buildingEntranceSettings.hidden = item.objectType !== "buildingEntrance";
  if (item.objectType === "buildingEntrance") {
    elements.entranceType.value = item.entranceType ?? "main";
    elements.publicAccess.checked = item.publicAccess !== false;
    elements.wheelchairAccessible.checked = item.wheelchairAccessible === true;
    elements.guideTarget.checked = item.guideTarget !== false;
    elements.buildingId.value = item.buildingId ?? "";
  }
}

/** 右側設定フォームの変更内容を選択オブジェクトへ反映する。 */
function updateSelectedFromForm() {
  const item = getSelectedObject();
  const layout = getCurrentLayout();
  if (!item || !layout) {
    return;
  }
  if (isObjectLocked(item)) {
    updateSettings();
    return;
  }
  const originalName = item.name || "";
  const originalGeneratedName = `${getParkingSpaceLabel(item.spaceType)} ${mapDisplay.spaceName(item)}`;
  const generatedParkingName = originalName === originalGeneratedName || /^(普通車|軽|車椅子|EV|駐車区画)\s+\d+$/.test(originalName);
  const preserveCustomParkingName = elements.name.value.trim() !== originalName || !generatedParkingName;
  if (item.objectType === "parkingSpace") {
    const raw = String(elements.spaceNumber.value ?? "").normalize("NFKC").trim();
    const group = String(elements.spaceGroup.value ?? "").normalize("NFKC").trim().replace(/(?:区画|列)$/u, "").slice(0,8);
    const kind = elements.spaceGroupKind.value === "area" ? "area" : "row";
    const valid = /^\d{1,8}$/.test(raw);
    const conflict = valid && mapDisplay.numberConflict(item,layout,raw,group,kind);
    const error = !valid ? "番号は1〜8桁の数字で入力してください。" : conflict ? "同じ列・区画内で番号が重複しています。別の番号を入力してください。" : "";
    elements.spaceNumberError.textContent = error;
    elements.spaceNumber.setCustomValidity?.(error);
    if (error) { elements.spaceNumber.reportValidity?.(); return; }
    item.spaceNumber = mapDisplay.normalizeNumber(raw);
    item.spaceGroup = group;
    item.spaceGroupKind = kind;
    elements.spacePreview.textContent = mapDisplay.spaceName(item);
  }
  item.name = elements.name.value.trim() || item.uid;
  // 番号・名称だけの編集で、小数寸法や斜めの共有辺を丸めない。
  const inputX = Number(elements.x.value) || 0;
  const inputY = Number(elements.y.value) || 0;
  item.rotation = Number(elements.rotation.value) || 0;
  {
    const minimumSize = getMinimumObjectSize(item);
    const previousWidth = Math.max(minimumSize, Number(item.width) || minimumSize);
    const previousHeight = Math.max(minimumSize, Number(item.height) || minimumSize);
    const nextWidth = Math.max(minimumSize, Number(elements.width.value) || minimumSize);
    const nextHeight = Math.max(minimumSize, Number(elements.height.value) || minimumSize);

    if (POLYGON_OBJECT_TYPES.has(item.objectType)
        && (Math.abs(nextWidth - previousWidth) > 0.0001
          || Math.abs(nextHeight - previousHeight) > 0.0001)) {
      const points = structuredClone(getPolygonPoints(item) ?? []);
      const scaleX = nextWidth / previousWidth;
      const scaleY = nextHeight / previousHeight;
      item.polygonPoints = points.map((point) => ({
        x: Math.max(0, Math.min(nextWidth, Number(point.x) * scaleX)),
        y: Math.max(0, Math.min(nextHeight, Number(point.y) * scaleY)),
      }));
    }

    item.width = nextWidth;
    item.height = nextHeight;
  }
  if (item.objectType === "road") {
    const previousDirection = item.trafficDirection ?? "twoWay";
    const previousDefaultName = previousDirection === "oneWay" ? "一方通行" : "車道";
    item.trafficDirection = elements.roadDirection.value;
    if (item.name === previousDefaultName) {
      item.name = item.trafficDirection === "oneWay" ? "一方通行" : "車道";
      elements.name.value = item.name;
    }
  }
  if (item.objectType === "parkingEntrance") {
    const accessNames = {
      entrance: "駐車場入口",
      exit: "駐車場出口",
      both: "駐車場出入口",
    };
    const previousAccessType = item.accessType ?? "both";
    item.accessType = elements.parkingAccessType.value;
    if (item.name === accessNames[previousAccessType]) {
      item.name = accessNames[item.accessType];
      elements.name.value = item.name;
    }
  }
  if (item.objectType === "building") {
    const destinationId = elements.buildingDestination.value;
    const destination = getAdminDestinations().find(
      (candidate) => candidate.buildingId === destinationId,
    );
    if (destination) {
      item.buildingId = destination.buildingId;
      item.name = destination.name;
      elements.name.value = item.name;
      elements.buildingObjectId.value = item.buildingId;
    } else {
      item.buildingId = elements.buildingObjectId.value.trim();
    }
    item.labelAutoScale = elements.buildingLabelAutoScale.checked;
    if (!item.labelAutoScale) {
      item.labelFontSize = Math.max(3, Math.min(18, Number(elements.buildingLabelFontSize.value) || 6));
    }
  }
  if (["nationalRoad", "prefecturalRoad"].includes(item.objectType)) {
    item.routeNumber = elements.roadSignRouteNumber.value.trim();
    item.prefectureName = elements.roadSignPrefecture.value.trim()
      || getCurrentFacilityRecord()?.prefecture
      || "";
  }
  if (item.objectType === "roadSign") {
    const previousType = item.signType ?? "nationalRoute";
    const signNames = {
      nationalRoute: "国道標識",
      prefecturalRoute: `${item.prefectureName || "都道府県"}道標識`,
      noEntry: "車両進入禁止",
      stop: "一時停止",
    };
    item.signType = elements.roadSignType.value;
    item.routeNumber = elements.roadSignRouteNumber.value.trim();
    item.prefectureName = elements.roadSignPrefecture.value.trim();
    if (item.name === signNames[previousType] || item.name === "道路標識") {
      item.name = item.signType === "prefecturalRoute"
        ? `${item.prefectureName || "都道府県"}道標識`
        : ({ nationalRoute: "国道標識", noEntry: "車両進入禁止", stop: "一時停止" }[item.signType] ?? "道路標識");
      elements.name.value = item.name;
    }
  }
  if (item.objectType === "parkingSpace") {
    const previousType = item.spaceType ?? "standard";
    item.spaceType = elements.spaceType.value;
    item.status = elements.spaceStatus.value;

    if (item.spaceType !== previousType) {
      const preset = PARKING_SPACE_PRESETS[item.spaceType] ?? PARKING_SPACE_PRESETS.standard;
      item.width = preset.widthMeters / getLayoutScale(layout);
      item.height = preset.lengthMeters / getLayoutScale(layout);
      elements.spaceMarkingStyle.value = preset.markingStyle || "photoStall";
      elements.spaceMarkingColor.value = preset.markingColor || "#ffffff";
      if (!preset.guidable) {item.status="unavailable";elements.spaceStatus.value="unavailable";}
      item.physicalWidthMeters = preset.widthMeters;
      item.physicalLengthMeters = preset.lengthMeters;

      if (!item.spaceNumber) {
        const legacyMatch = String(item.name ?? "").match(/(\d{1,4})$/);
        item.spaceNumber = legacyMatch ? String(Number(legacyMatch[1])).padStart(3, "0") : null;
      }
      if (item.spaceNumber && !preserveCustomParkingName) {
        item.name = `${getParkingSpaceLabel(item.spaceType)} ${mapDisplay.spaceName(item)}`;
        elements.name.value = item.name;
      }
    }

    if (!preserveCustomParkingName) {
      item.name = `${getParkingSpaceLabel(item.spaceType)} ${mapDisplay.spaceName(item)}`;
      elements.name.value = item.name;
    }
    item.markingStyle = elements.spaceMarkingStyle.value;
    item.markingColor = elements.spaceMarkingColor.value;
    item.markingWidth = Math.max(0.2, Number(elements.spaceMarkingWidth.value) || 0.35);
  }
  if (item.objectType === "buildingEntrance") {
    item.entranceType = elements.entranceType.value;
    item.publicAccess = elements.publicAccess.checked;
    item.wheelchairAccessible = elements.wheelchairAccessible.checked;
    item.guideTarget = elements.guideTarget.checked;
    item.buildingId = elements.buildingId.value.trim();
  }
  const finalPosition = clampObjectPosition(item, inputX, inputY, layout);
  item.x = finalPosition.x;
  item.y = finalPosition.y;
  if (item.objectType === "roadSign") {
    attachRoadSignToSurface(item, layout);
  }
  syncLinkedRoadSigns(layout);
  syncRoadTrafficControls(layout);
  saveLocal();
  render();
}

/** 選択オブジェクトを新しいUIDで複製し、少しずらした位置へ配置する。 */
function duplicateSelected() {
  const item = getSelectedObject();
  const layout = getCurrentLayout();
  if (!item || !layout || isObjectLocked(item)) {
    return;
  }

  if (item.objectType === "parkingSpace" && elements.snapEnabled.checked && elements.parkingSnapStrong.checked) {
    return createAdjacentSpaces(null, 1);
  }
  const copy = structuredClone(item);
  copy.uid = createUid(item.objectType);

  if (item.objectType === "parkingSpace") {
    delete copy.spaceNumber;
    assignParkingSpaceNumber(copy, layout);
  } else {
    copy.name = `${item.name} コピー`;
  }

  if (item.objectType === "roadSign") {
    delete copy.linkedRoadUid;
    delete copy.roadAnchorX;
    delete copy.roadAnchorY;
    delete copy.roadRotationOffset;
  }

  if (item.objectType === "building") {
    copy.buildingId = "";
  }

  const requested = clampObjectPosition(
    copy,
    (Number(copy.x) || 0) + 20,
    (Number(copy.y) || 0) + 20,
    layout,
  );
  copy.x = Math.round(requested.x * 100) / 100;
  copy.y = Math.round(requested.y * 100) / 100;

  layout.objects.push(copy);
  state.selectedUid = copy.uid;
  syncRoadTrafficControls(layout);
  saveLocal();
  render();
}

/** 選択オブジェクトを現在施設のレイアウトから削除する。 */
function deleteSelected() {
  const layout = getCurrentLayout();
  if (!layout || !state.selectedUid) {
    return;
  }

  const deleted = layout.objects.find((item) => item.uid === state.selectedUid) ?? null;
  if (isObjectLocked(deleted)) {
    return;
  }
  layout.objects = layout.objects.filter((item) => item.uid !== state.selectedUid);

  if (deleted?.objectType === "building" && deleted.buildingId) {
    const sameBuildingIdStillExists = layout.objects.some(
      (item) =>
        item.objectType === "building"
        && item.buildingId === deleted.buildingId,
    );
    if (!sameBuildingIdStillExists) {
      layout.objects.forEach((item) => {
        if (item.objectType === "buildingEntrance" && item.buildingId === deleted.buildingId) {
          item.buildingId = "";
        }
      });
    }
  }

  state.selectedUid = null;
  syncLinkedRoadSigns(layout);
  syncRoadTrafficControls(layout);
  saveLocal();
  render();
}



/* =========================================================
   Supabaseを使った自動反映
   ========================================================= */

/** 公開設定が入力済みか確認する。秘密鍵は使用しない。 */
function getRemoteConfig() {
  const config = window.PARKING_REMOTE_CONFIG ?? {};
  const url = String(config.supabaseUrl ?? "").replace(/\/$/, "");
  const publishableKey = String(config.publishableKey ?? "");
  return {
    enabled: config.enabled === true && /^https:\/\//.test(url) && publishableKey.length > 10,
    url,
    publishableKey,
  };
}

/** クラウド同期状態の表示を更新する。 */
function updateCloudStatus(message = null) {
  const config = getRemoteConfig();
  if (message) {
    elements.cloudStatus.textContent = message;
    return;
  }
  if (!config.enabled) {
    elements.cloudStatus.textContent = "クラウド連携は未設定です。sync-config.js を設定してください。";
  } else if (state.remoteAccessToken) {
    elements.cloudStatus.textContent = "ログイン済みです。編集内容は自動反映されます。";
  } else {
    elements.cloudStatus.textContent = "クラウド連携設定済みです。管理者ログインが必要です。";
  }
}

async function checkAdminPermission(token) {
  const config=getRemoteConfig();
  const r=await fetch(config.url+"/rest/v1/rpc/parking_admin_authorized",{
    method:"POST",headers:{apikey:config.publishableKey,Authorization:"Bearer "+token,"Content-Type":"application/json"},body:"{}",signal:AbortSignal.timeout(10000)});
  return r.ok && await r.json() === true;
}
let refreshAdminPending=null;
async function refreshAdminAccess() {
  if (!state.remoteAccessToken) return null;
  if (!state.remoteRefreshToken || Date.now()+120000<state.remoteExpiresAt) return state.remoteAccessToken;
  if (refreshAdminPending) return refreshAdminPending;
  const revision=state.remoteSessionRevision;
  const config=getRemoteConfig();
  refreshAdminPending=(async()=>{
    try {
      const r=await fetch(config.url+"/auth/v1/token?grant_type=refresh_token",{method:"POST",headers:{apikey:config.publishableKey,"Content-Type":"application/json"},body:JSON.stringify({refresh_token:state.remoteRefreshToken}),signal:AbortSignal.timeout(10000)});
      if(!r.ok) throw Error("refresh failed");
      const d=await r.json();
      if(!d.access_token || !await checkAdminPermission(d.access_token)) throw Error("permission denied");
      if(revision!==state.remoteSessionRevision) return null;
      state.remoteAccessToken=d.access_token; state.remoteRefreshToken=d.refresh_token; state.remoteExpiresAt=Date.now()+Number(d.expires_in||3600)*1000;
      try {sessionStorage.setItem("parkingAdminRemoteToken",d.access_token);} catch {}
      return d.access_token;
    } catch {if(revision===state.remoteSessionRevision) remoteLogout();return null;}
    finally {refreshAdminPending=null;}
  })();
  return refreshAdminPending;
}
/** Supabase Authにメール・パスワードでログインする。 */
async function remoteLogin() {
  const config = getRemoteConfig();
  if (!config.enabled) {
    updateCloudStatus("sync-config.js の Supabase 設定が必要です。");
    return;
  }
  const email = elements.cloudEmail.value.trim();
  const password = elements.cloudPassword.value;
  if (!email || !password) {
    updateCloudStatus("管理者メールとパスワードを入力してください。");
    return;
  }

  updateCloudStatus("ログインしています…");
  const sessionRevision = ++state.remoteSessionRevision;
  try {
    const response = await fetch(`${config.url}/auth/v1/token?grant_type=password`, {
      method: "POST",
      headers: {
        apikey: config.publishableKey,
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ email, password }),
      signal: AbortSignal.timeout(10000),
    });
    const data = await response.json().catch(() => ({}));
    if (sessionRevision !== state.remoteSessionRevision) return;
    if (!response.ok || !data.access_token) {
      updateCloudStatus("メールアドレスとパスワードを確認してください。");
      return;
    }

    if (!await checkAdminPermission(data.access_token)) {
      updateCloudStatus("管理者権限がありません。管理者として登録されたアカウントを使用してください。");
      return;
    }
    if (sessionRevision !== state.remoteSessionRevision) return;
    state.remoteAccessToken = data.access_token;
    state.remoteRefreshToken = data.refresh_token || null;
    state.remoteExpiresAt = Date.now() + Number(data.expires_in || 3600)*1000;
    try {
      sessionStorage.setItem("parkingAdminRemoteToken", state.remoteAccessToken);
    } catch {
      // 保存が禁止されている環境では、このページを開いている間だけログインする。
    }
    elements.cloudPassword.value = "";
    updateCloudStatus("ログインしました。クラウドデータを読み込んでいます。");
    const loaded=await loadRemoteLayouts();
    if (sessionRevision !== state.remoteSessionRevision) return;
    if(!loaded){remoteLogout();updateCloudStatus("認証は成功しましたが、クラウドの初期読込に失敗しました。接続を確認して再ログインしてください。");return;}
    document.dispatchEvent?.(new Event("parking:admin-auth"));
    // 管理者ログインが確認できた時点で全施設・既存店舗の音声を生成待ちへ登録。
    void window.ParkingAdminVoice?.requestBackfill?.();
  } catch {
    if (sessionRevision === state.remoteSessionRevision) {
      updateCloudStatus("ログインできませんでした。ネットワーク接続を確認してください。");
    }
  }
}

/** 同一施設への保存を直列化し、遅い古い通信が新しい編集を上書きするのを防ぐ。 */
function syncLayoutByFacilityId(facilityId, snapshot) {
  const sessionRevision = state.remoteSessionRevision;
  const previous = state.remoteSyncQueues.get(facilityId) ?? Promise.resolve();
  const pending = previous.catch(() => false).then(() => {
    if (sessionRevision !== state.remoteSessionRevision) return false;
    return uploadLayoutByFacilityId(facilityId, snapshot);
  });
  state.remoteSyncQueues.set(facilityId, pending);
  void pending.finally(() => {
    if (state.remoteSyncQueues.get(facilityId) === pending) {
      state.remoteSyncQueues.delete(facilityId);
    }
  });
  return pending;
}

/**
 * 私的実験地点のGPSは、管理レイアウトの形状と別管理にする。
 * 公開読取が可能なクラウドへ送る際、航空写真の座標を含めない。
 * 管理者端末の編集用航空写真はローカルに保持する。
 */
function layoutForRemoteUpload(layout) {
  const facility = state.facilities.find(item => item.id === layout?.facilityId);
  return facility?.requiresLocalCalibration
    ? { ...layout, background: null }
    : layout;
}

/** 指定施設のレイアウトをクラウドへ保存する。 */
async function uploadLayoutByFacilityId(facilityId, snapshot) {
  if (!facilityId) return false;
  const config = getRemoteConfig();
  const layout = snapshot ?? state.layouts[facilityId] ?? null;
  if (!config.enabled || !state.remoteAccessToken || !layout) {
    return false;
  }

  const sessionRevision = state.remoteSessionRevision;
  try {
    const response = await fetch(`${config.url}/rest/v1/parking_layouts?on_conflict=facility_id`, {
      method: "POST",
      headers: {
        apikey: config.publishableKey,
        Authorization: `Bearer ${state.remoteAccessToken}`,
        "Content-Type": "application/json",
        Prefer: "resolution=merge-duplicates,return=minimal",
      },
      body: JSON.stringify({
        facility_id: layout.facilityId,
        layout_data: layoutForRemoteUpload(layout),
        updated_at: new Date().toISOString(),
      }),
      signal: AbortSignal.timeout(10000),
    });

    if (sessionRevision !== state.remoteSessionRevision) return false;

    if (response.ok) {
      updateCloudStatus(`自動反映済み：${new Date().toLocaleTimeString("ja-JP")}`);
      // 新規店舗・店舗名称の変更に追従。Supabase保存が成功した場合のみ登録する。
      const facility = state.facilities.find(f => f.id === facilityId);
      void window.ParkingAdminVoice?.queueLayout?.(
        facility, layout, config, state.remoteAccessToken);
      return true;
    }

    if (response.status === 401) {
      remoteLogout();
      updateCloudStatus("ログインの有効期限が切れました。もう一度ログインしてください。");
    } else {
      updateCloudStatus("保存できません。ログイン状態と編集権限を確認してください。");
    }
  } catch {
    if (sessionRevision === state.remoteSessionRevision) {
      updateCloudStatus("クラウド保存に失敗しました。ネットワーク接続を確認してください。");
    }
  }
  return false;
}

/** 現在施設のレイアウトをクラウドへ保存する。 */
async function syncCurrentLayout() {
  return syncLayoutByFacilityId(state.facilityId);
}

/** 連続編集時の通信をまとめ、約1秒後に現在施設を保存する。 */
function scheduleRemoteSync() {
  if (!getRemoteConfig().enabled || !state.remoteAccessToken || !state.facilityId) {
    return;
  }

  const facilityId = state.facilityId;
  const previousTimer = state.remoteSyncTimers.get(facilityId);
  if (previousTimer !== undefined) {
    clearTimeout(previousTimer);
  }

  const timer = setTimeout(() => {
    state.remoteSyncTimers.delete(facilityId);
    void syncLayoutByFacilityId(facilityId);
  }, 1000);
  state.remoteSyncTimers.set(facilityId, timer);
}

/** クラウド上の全レイアウトを取得して端末内データへ反映する。 */
async function loadRemoteLayouts() {
  const config = getRemoteConfig();
  if (!config.enabled || !state.remoteAccessToken) {
    updateCloudStatus("クラウドから読むには管理者ログインが必要です。");
    return;
  }
  updateCloudStatus("クラウドから読み込んでいます…");
  const localRevision = state.localRevision;
  const sessionRevision = state.remoteSessionRevision;
  try {
    const response = await fetch(`${config.url}/rest/v1/parking_layouts?select=facility_id,layout_data`, {
      headers: {
        apikey: config.publishableKey,
        Authorization: `Bearer ${state.remoteAccessToken}`,
      },
      signal: AbortSignal.timeout(10000),
    });
    if (sessionRevision !== state.remoteSessionRevision) return;
    if (!response.ok) {
      updateCloudStatus("クラウドから読み込めませんでした。");
      return;
    }
    const rows = await response.json();
    if (sessionRevision !== state.remoteSessionRevision) return;
    if (!Array.isArray(rows)) throw new Error("レイアウト一覧が不正です。");
    const incoming = Object.fromEntries(rows.map((row) => [row.facility_id, row.layout_data]));
    validateLayoutCollection(incoming);
    // 読み込み待ち中の編集を古いクラウドデータで消さない。
    if (localRevision !== state.localRevision || state.drag || state.resize || state.vertexDrag) {
      updateCloudStatus("読み込み中に編集されたため反映を中止しました。編集を保存してから再読込してください。");
      return;
    }
    // Keep a recovery snapshot before replacing any locally edited map.
    try { if(Object.keys(state.layouts).length) localStorage.setItem("parkingAdminBeforeCloudLoad",JSON.stringify(state.layouts)); } catch {}
    rows.forEach((row) => {
      if (row?.facility_id && row.layout_data && Array.isArray(row.layout_data.objects)) {
        const local=state.layouts[row.facility_id];
        const privateMap=state.facilities.find(item=>item.id===row.facility_id)?.requiresLocalCalibration;
        state.layouts[row.facility_id] = privateMap && local?.background && !row.layout_data.background ? {...row.layout_data,background:local.background} : row.layout_data;
      }
    });
    if (state.facilityId) ensureLayout(state.facilityId);
    state.selectedUid = null;
    window.ParkingEditor?.resetHistory();
    persistLocalLayouts();
    render();
    updateCloudStatus(`クラウドから${rows.length}件読み込みました。`);
    return true;
  } catch {
    if (sessionRevision === state.remoteSessionRevision) {
      updateCloudStatus("クラウドから読み込めませんでした。接続とレイアウトデータを確認してください。");
    }
  }
}

/** 保存済みセッションがあれば自動反映を再開する。 */
function restoreRemoteSession() {
  if (!getRemoteConfig().enabled) {
    updateCloudStatus();
    return;
  }
  try {
    state.remoteAccessToken = sessionStorage.getItem("parkingAdminRemoteToken");
  } catch {
    state.remoteAccessToken = null;
  }
  updateCloudStatus();
}

/** 管理者ログアウト。端末内レイアウトは消さない。 */
function remoteLogout() {
  state.remoteSessionRevision += 1;
  state.remoteAccessToken = null;
  state.remoteRefreshToken = null;
  state.remoteExpiresAt = 0;
  state.remoteSyncTimers.forEach(clearTimeout);
  state.remoteSyncTimers.clear();
  try { sessionStorage.removeItem("parkingAdminRemoteToken"); } catch {}
  updateCloudStatus("クラウドからログアウトしました。端末内の編集データは残っています。");
  document.dispatchEvent?.(new Event("parking:admin-auth"));
}


/* =========================================================
   保存・入出力
   ========================================================= */

/** 端末保存の成功・失敗を表示し、保存できたという誤認を防ぐ。 */
function persistLocalLayouts() {
  state.localRevision += 1;
  try {
    localStorage.setItem("parkingAdminLayoutsV1", JSON.stringify(state.layouts));
    elements.localSaveStatus.textContent = "端末に保存しました。";
    return true;
  } catch {
    elements.localSaveStatus.textContent = "端末に保存できませんでした。ページを閉じる前にJSON出力でバックアップしてください。";
    return false;
  }
}

/** 編集を端末に保存し、ログイン中ならクラウド保存を予約する。 */
function saveLocal() {
  const layout=getCurrentLayout();
  if(layout) {
    initializePhotoScale(layout);
    for(const item of layout.objects)if(item.objectType==="parkingSpace"){
      item.physicalWidthMeters=item.width*getLayoutScale(layout);item.physicalLengthMeters=item.height*getLayoutScale(layout);
    }
  }
  window.ParkingEditor?.record();
  persistLocalLayouts();
  scheduleRemoteSync();
}

/** localStorageに保存された編集データを起動時に復元する。 */
function restoreLocal() {
  try {
    const saved = JSON.parse(localStorage.getItem("parkingAdminLayoutsV1") ?? "null");
    if (saved && typeof saved === "object" && !Array.isArray(saved)) {
      const allowed = new Set([...state.facilities.map(f => f.id), getExperimentFacility().id]);
      state.layouts = Object.fromEntries(Object.entries(saved).filter(([id]) => allowed.has(id)));
      saveLocal();
    }
  } catch {
    state.layouts = {};
  }
}

/** 文字列をBlob化し、指定ファイル名でブラウザーへダウンロードさせる。 */
function downloadText(filename, text, type) {
  const blob = new Blob([text], { type });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 0);
}

/** 全レイアウトをバックアップ・再読込用JSONとして出力する。 */
function exportJson() {
  downloadText("parking-layouts.json", `${JSON.stringify(state.layouts, null, 2)}\n`, "application/json");
}

/** クラウド未使用時の互換手段としてユーザー用 parking-layouts.js を出力する。 */
function exportUserJs() {
  const text = `"use strict";\n\nwindow.PARKING_LAYOUT_SCHEMA_VERSION = 1;\nwindow.PARKING_LAYOUTS = Object.freeze(${JSON.stringify(state.layouts, null, 2)});\n`;
  downloadText("parking-layouts.js", text, "text/javascript");
}

/** 管理画面から選択したレイアウトJSONを検証して読み込む。 */
async function importJson(file) {
  if (!file) {
    return;
  }
  const data = JSON.parse(await file.text());
  validateLayoutCollection(data);
  const allowed = new Set([...state.facilities.map(f => f.id), getExperimentFacility().id]);
  state.layouts = Object.fromEntries(Object.entries(data).filter(([id]) => allowed.has(id)));
  window.ParkingEditor?.resetHistory();
  if (state.facilityId) ensureLayout(state.facilityId);
  state.selectedUid = null;
  saveLocal();
  render();
}

/** 全件を検証してから置き換える。不正な1件のために編集済みデータを失わない。 */
function validateLayoutCollection(data) {
  if (!data || typeof data !== "object" || Array.isArray(data)) {
    throw new Error("レイアウトJSONの形式が正しくありません。");
  }
  Object.entries(data).forEach(([facilityId, layout]) => {
    if (["__proto__", "constructor", "prototype"].includes(facilityId)
        || !layout || typeof layout !== "object" || Array.isArray(layout)
        || layout.facilityId !== facilityId || !Array.isArray(layout.objects)) {
      throw new Error("施設IDが一致しないか、objects が不足しています。");
    }
    if (layout.canvas != null && (typeof layout.canvas !== "object" || Array.isArray(layout.canvas))) {
      throw new Error("canvas は幅・高さを持つオブジェクトで指定してください。");
    }
    for (const key of ["width", "height", "scaleMetersPerPixel"]) {
      const value = layout.canvas?.[key];
      if (value != null && (!Number.isFinite(value) || value <= 0)) {
        throw new Error("キャンバスの寸法・縮尺には正の数値が必要です。");
      }
    }
    if (layout.background != null) {
      const background = layout.background;
      if (typeof background !== "object" || Array.isArray(background)
          || !Number.isFinite(background.centerLat) || Math.abs(background.centerLat) > 90
          || !Number.isFinite(background.centerLng) || Math.abs(background.centerLng) > 180
          || !Number.isInteger(background.zoom) || background.zoom < 0 || background.zoom > 22) {
        throw new Error("航空写真の緯度・経度・ズームが不正です。");
      }
    }
    const uids = new Set();
    layout.objects.forEach((item) => {
      if (!item || typeof item !== "object" || Array.isArray(item)
          || typeof item.uid !== "string" || !item.uid || uids.has(item.uid)
          || typeof item.objectType !== "string" || !item.objectType
          || !Number.isFinite(item.x) || !Number.isFinite(item.y)) {
        throw new Error("オブジェクトのID・種類・座標が不正か、IDが重複しています。");
      }
      uids.add(item.uid);
      for (const key of ["width", "height"]) {
        if (item[key] != null && (!Number.isFinite(item[key]) || item[key] <= 0)) {
          throw new Error("オブジェクトの幅・高さには正の数値が必要です。");
        }
      }
      if (item.rotation != null && !Number.isFinite(item.rotation)) {
        throw new Error("回転角度には数値が必要です。");
      }
      if (item.polygonPoints != null && (!Array.isArray(item.polygonPoints)
          || item.polygonPoints.length < 3
          || item.polygonPoints.some((point) => !point || !Number.isFinite(point.x) || !Number.isFinite(point.y)))) {
        throw new Error("多角形には数値座標の頂点が3個以上必要です。");
      }
    });
  });
}

/* =========================================================
   テーマと初期化
   ========================================================= */

function applyTheme(theme) {
  document.documentElement.dataset.theme = theme;
  elements.themeButton.textContent = theme === "dark" ? "ライトモード" : "ダークモード";
  try {
    localStorage.setItem("parkingAdminTheme", theme);
  } catch {}
}

/** 保存済みテーマを復元し、未設定ならOSの配色設定を初期値にする。 */
function initializeTheme() {
  let theme = null;
  try {
    theme = localStorage.getItem("parkingAdminTheme");
  } catch {}
  if (theme !== "dark" && theme !== "light") {
    theme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  }
  applyTheme(theme);
}

/** 岡山理科大学正門の実験用駐車場情報を管理画面向けに返す。 */
function getExperimentFacility() {
  return {
    id: "ous-main-gate-experiment",
    name: "実験用駐車場（岡山理科大学正門）",
    prefecture: "岡山県",
    latitude: 34.6998,
    longitude: 133.9280,
    locationVerified: true,
    locationVerificationDate: "2026-09-28",
    locationSource: "岡山理科大学所在地",
    coordinateSource: "研究用固定座標",
    operatingStatus: "experiment",
  };
}

/**
 * 施設の登録座標がない場合、国土地理院の地名検索APIへ施設名と都道府県を渡し、
 * 最上位候補の座標を航空写真の中心として保存する。
 *
 * 店舗名検索で必ず一致する保証はないため、既存の手動位置調整も残す。
 */
async function locateFacilityForBackground(facility, layout, options = {}) {
  const { force = false } = options;
  if (!facility || !layout) {
    return;
  }

  /*
   * 旧版では「都道府県＋店舗名」の検索結果1件目を自動採用していた。
   * その方式で保存された背景は誤店舗の可能性があるため、
   * 2026-09-28の所在地監査後は確認済み住所へ自動補正する。
   *
   * 管理者が手動調整した背景は manuallyAdjusted=true になるため、
   * 通常の施設切替では上書きしない。「店舗位置へ戻す」のときだけ force=true。
   */
  const isLegacyNameSearch =
    layout.background?.locatedBy === "gsi-search" &&
    layout.background?.manuallyAdjusted !== true;

  if (layout.background && !force && !isLegacyNameSearch) {
    return;
  }

  if (facility.requiresLocalCalibration) {
    // 実際の道の駅の所在地を検索しない。GPSを使う場合は管理者が明示的に実行する。
    elements.backgroundStatus.textContent =
      `「${facility.name}」は録画・実験用です。「現在地を中心にする」を押して実験場所を指定してください。`;
    return;
  }
  if (facility.locationVerified !== true) {
    elements.backgroundStatus.textContent =
      `「${facility.name}」は所在地未確認のため、自動で航空写真を設定しません。`;
    return;
  }

  elements.backgroundStatus.textContent =
    `「${facility.name}」の確認済み所在地へ移動しています…`;

  /*
   * 公式MAP等から直接座標を確認できた店舗は、その固定座標を最優先する。
   * 住所検索による町丁目代表点へのずれを避けるため。
   */
  if (Number.isFinite(facility.latitude) && Number.isFinite(facility.longitude)) {
    layout.background = {
      type: "gsi-seamlessphoto",
      centerLat: facility.latitude,
      centerLng: facility.longitude,
      zoom: 18,
      opacity: 0.75,
      locatedBy: "verified-coordinate",
      locationQuery: facility.address || facility.name,
      locationSource: facility.locationSource ?? "",
      coordinateSource: facility.coordinateSource ?? "確認済み座標",
      manuallyAdjusted: false,
    };
    layout.mapMode = "hybrid";
    saveLocal();
    render();
    elements.backgroundStatus.textContent =
      `確認済み座標で「${facility.name}」を表示しました。必要なら写真を微調整してください。`;
    return;
  }

  /*
   * 固定座標がない店舗は、店舗名ではなく監査済みの「完全な住所」を
   * 国土地理院の住所検索へ渡す。これにより同名店舗・別地域への誤移動を防ぐ。
   */
  const query = String(facility.address ?? "").trim();
  if (!query) {
    elements.backgroundStatus.textContent =
      `「${facility.name}」には確認済み住所がありません。自動位置設定を中止しました。`;
    return;
  }

  try {
    const response = await fetch(
      `https://msearch.gsi.go.jp/address-search/AddressSearch?q=${encodeURIComponent(query)}`,
      { cache: "no-store" },
    );
    if (!response.ok) {
      throw new Error("address search failed");
    }

    const data = await response.json();
    const candidates = Array.isArray(data) ? data : (data.features ?? []);
    const feature = candidates[0];
    const coordinates = feature?.geometry?.coordinates;
    const longitude = Number(coordinates?.[0]);
    const latitude = Number(coordinates?.[1]);

    if (!Number.isFinite(latitude) || !Number.isFinite(longitude)) {
      throw new Error("verified address not found");
    }

    layout.background = {
      type: "gsi-seamlessphoto",
      centerLat: latitude,
      centerLng: longitude,
      zoom: 18,
      opacity: 0.75,
      locatedBy: "verified-address",
      locationQuery: query,
      resolvedAddressTitle: feature?.properties?.title ?? "",
      locationSource: facility.locationSource ?? "",
      coordinateSource: "確認済み住所から国土地理院住所検索",
      manuallyAdjusted: false,
    };
    layout.mapMode = "hybrid";
    saveLocal();
    render();
    elements.backgroundStatus.textContent =
      `確認済み住所「${query}」を基準に表示しました。航空写真で敷地を確認し、必要なら微調整してください。`;
  } catch {
    elements.backgroundStatus.textContent =
      `確認済み住所「${query}」を位置検索できませんでした。緯度・経度を直接指定してください。`;
  }
}

/** 現在選択中の施設データを返す。 */
function getCurrentFacilityRecord() {
  const experiment = getExperimentFacility();
  return state.facilityId === experiment.id
    ? experiment
    : state.facilities.find((item) => item.id === state.facilityId) ?? null;
}

/**
 * 背景位置を店舗マスターの確認済み所在地へ戻す。
 * 手動調整をやり直したい場合や、旧版で別店舗を表示していた場合に使用する。
 */
async function resetBackgroundToFacilityLocation() {
  const layout = getCurrentLayout();
  const facility = getCurrentFacilityRecord();
  if (!layout || !facility) {
    return;
  }
  if (facility.requiresLocalCalibration) {
    useCurrentLocationForBackground();
    return;
  }
  await locateFacilityForBackground(facility, layout, { force: true });
}

/** 左側に、位置監査済み住所と店舗状態を表示する。 */
function updateFacilityLocationSummary(facility) {
  if (!facility) {
    elements.facilityAddress.textContent = "";
    return;
  }

  const parts = [];
  if (facility.requiresLocalCalibration) {
    parts.push("研究用所在地：現在地（実際の施設住所ではありません）");
    parts.push("現在地を取得して航空写真を合わせてください");
  } else if (facility.address) {
    parts.push(`確認済み住所：${facility.address}`);
  }
  if (facility.locationVerificationDate) {
    parts.push(`確認日：${facility.locationVerificationDate}`);
  }
  if (facility.statusNote) {
    parts.push(facility.statusNote);
  }
  if (Array.isArray(facility.destinations) && facility.destinations.length > 0) {
    parts.push(`目的店舗：${facility.destinations.map((item) => item.name).join(" / ")}`);
  }
  if (facility.operatingStatus === "opening-scheduled" && !facility.statusNote) {
    parts.push("開業予定施設です。航空写真に完成店舗が写っていない場合があります。");
  }
  elements.facilityAddress.textContent = parts.join(" / ");
}

/** 選択した都道府県に属する施設だけを施設プルダウンへ表示する。 */
function renderFacilityOptions(prefecture, preferredFacilityId = null) {
  const experiment = getExperimentFacility();
  const municipality = elements.municipalitySelect?.value || "";
  const facilities = state.facilities.filter(facility => facility.prefecture === prefecture && (!municipality || regionMunicipality(facility) === municipality));

  elements.facilitySelect.replaceChildren();

  if (prefecture === experiment.prefecture && (!municipality || regionMunicipality(experiment) === municipality)) {
    elements.facilitySelect.add(
      new Option(`${experiment.name}`, experiment.id),
    );
  }

  facilities.forEach((facility) => {
    const suffix = facility.operatingStatus === "opening-scheduled"
      ? `（${facility.plannedOpen === "2026-11" ? "2026年11月開業予定" : "開業予定"}）`
      : "";
    elements.facilitySelect.add(new Option(`${getFacilityDisplayName(facility)}${suffix}`, facility.id));
  });

  if (preferredFacilityId
      && [...elements.facilitySelect.options].some((option) => option.value === preferredFacilityId)) {
    elements.facilitySelect.value = preferredFacilityId;
  }

  if (!elements.facilitySelect.options.length) elements.facilitySelect.add(new Option("登録施設なし", ""));
  state.facilityId = elements.facilitySelect.value || null;
  elements.facilitySelect.disabled = !state.facilityId;
  updateBuildingIdOptions();

  if (state.facilityId) {
    const facility = state.facilityId === experiment.id
      ? experiment
      : state.facilities.find((item) => item.id === state.facilityId);
    ensureLayoutMatchesFacility(facility);
    updateFacilityLocationSummary(facility);
    elements.facilityId.textContent = `facilityId: ${state.facilityId}`;
  } else {
    elements.facilityId.textContent = "該当する施設がありません。";
    elements.facilityAddress.textContent = "";
  }
}

/** 都道府県・施設選択を初期化し、研究上よく使う岡山県を初期表示する。 */
function initializeFacilities() {
  const prefectures = REGION_PREFECTURES;

  elements.prefectureSelect.replaceChildren();
  prefectures.forEach((prefecture) => {
    elements.prefectureSelect.add(new Option(prefecture, prefecture));
  });

  const initialPrefecture = prefectures.includes("岡山県") ? "岡山県" : prefectures[0];
  elements.prefectureSelect.value = initialPrefecture;
  renderMunicipalityOptions(initialPrefecture);
  renderFacilityOptions(initialPrefecture);
}

/** 都道府県変更時に施設候補とキャンバス表示を切り替える。 */
function renderMunicipalityOptions(prefecture) {
  const select = elements.municipalitySelect;
  if (!select) return;
  const cities = REGION_MUNICIPALITIES[prefecture] || [];
  select.replaceChildren(new Option("すべての市町村", ""));
  cities.forEach(city => select.add(new Option(city, city)));
  select.disabled = !cities.length;
  select.value = "";
}

function changePrefecture(resetMunicipality = true) {
  if (resetMunicipality) renderMunicipalityOptions(elements.prefectureSelect.value);
  cancelMapGesture();
  state.selectedUid = null;
  state.backgroundEdit = false;
  state.backgroundDrag = null;
  elements.backgroundEditButton.setAttribute("aria-pressed", "false");
  elements.backgroundEditButton.textContent = "写真を動かす";
  elements.canvas.classList.remove("is-background-editing", "is-panning");
  renderFacilityOptions(elements.prefectureSelect.value);
  render();
}

/** 施設変更時に対応するレイアウトへ編集対象を切り替える。 */
function changeFacility() {
  cancelMapGesture();
  state.facilityId = elements.facilitySelect.value;
  if(liveMonitor.panel?.open){
    liveMonitorSequence++;
    liveMonitor.published.disabled=true;
    liveMonitor.published.checked=false;
    liveMonitor.spaces.replaceChildren();
    liveMonitor.sessions.replaceChildren();
    liveMonitor.message.textContent="";
    liveMonitor.completion.textContent="";
    setLiveMonitorCounters(null);
    void refreshLiveMonitor();
  }
  updateBuildingIdOptions();
  state.selectedUid = null;
  state.backgroundEdit = false;
  state.backgroundDrag = null;
  elements.backgroundEditButton.setAttribute("aria-pressed", "false");
  elements.backgroundEditButton.textContent = "写真を動かす";
  elements.canvas.classList.remove("is-background-editing", "is-panning");
  const experiment = getExperimentFacility();
  const facility = state.facilityId === experiment.id
    ? experiment
    : state.facilities.find((item) => item.id === state.facilityId);
  ensureLayoutMatchesFacility(facility);
  elements.facilityId.textContent = `facilityId: ${state.facilityId}`;
  updateFacilityLocationSummary(facility);
  render();
}

/** キャンバス寸法とメートル換算係数を現在施設のレイアウトへ保存する。 */
function updateCanvasSettings() {
  const layout = getCurrentLayout();
  if (!layout) {
    return;
  }
  layout.canvas.width = Math.min(6000, Math.max(400, Number(elements.canvasWidth.value) || DEFAULT_CANVAS_WIDTH));
  layout.canvas.height = Math.min(6000, Math.max(300, Number(elements.canvasHeight.value) || DEFAULT_CANVAS_HEIGHT));
  const scale = Number(elements.canvasScale.value);
  if(Number.isFinite(scale) && scale>0 && scale!==getLayoutScale(layout))layout.canvas.scaleSource="manual";
  layout.canvas.scaleMetersPerPixel = Number.isFinite(scale) && scale > 0 ? scale : SCHEMATIC_METERS_PER_PIXEL;
  saveLocal();
  render();
}

/* =========================================================
   イベント
   ========================================================= */

/* 編集モードは同時に1つだけ有効にする。 */
document.querySelectorAll("[data-edit-mode]").forEach((button) => {
  button.addEventListener("click", () => setEditMode(button.dataset.editMode));
});

document.querySelectorAll("[data-add-object]").forEach((button) => {
  button.addEventListener("click", () => addObject(button.dataset.addObject, {
    spaceType: button.dataset.spaceType,
    trafficDirection: button.dataset.trafficDirection,
    accessType: button.dataset.accessType,
    signType: button.dataset.signType,
    pavementKind: button.dataset.pavementKind,
  }));
});

document.querySelector("#add-destination-building-button")?.addEventListener("click", () => {
  const destination = getAdminDestinations().find(
    (candidate) => candidate.buildingId === elements.destinationBuildingSelect?.value,
  );
  addObject("building", { destination });
});

document.querySelector("#add-parking-space-button")?.addEventListener("click", () => {
  addObject("parkingSpace", {
    spaceType: elements.newParkingSpaceType?.value ?? "standard",
  });
});

elements.canvas.addEventListener("click", (event) => {
  if (state.backgroundEdit || event.target.closest(".map-object")) {
    return;
  }

  /* 拡大縮小・形変更中は、空白クリックで選択を失わない。 */
  if (state.editMode !== "move") {
    return;
  }

  state.selectedUid = null;
  render();
});
elements.canvas.addEventListener("pointerdown", (event) => {
  startBackgroundDrag(event);
});
elements.canvas.addEventListener("pointermove", (event) => {
  moveBackgroundDrag(event);
  moveVertexDrag(event);
  moveResize(event);
  moveDrag(event);
});
elements.canvas.addEventListener("pointerup", (event) => {
  if (endBackgroundDrag(event)) return;
  if (endVertexDrag(event)) return;
  if (endResize(event)) return;
  endDrag(event);
});
elements.canvas.addEventListener("pointercancel", (event) => {
  if (endBackgroundDrag(event)) return;
  if (endVertexDrag(event)) return;
  if (endResize(event)) return;
  endDrag(event);
});
elements.canvas.addEventListener("wheel", (event) => {
  if (!state.backgroundEdit) return;
  event.preventDefault();
  changeBackgroundZoom(event.deltaY < 0 ? 1 : -1);
}, { passive: false });

document.querySelector("#cloud-login-button").addEventListener("click", () => void remoteLogin());
document.querySelector("#cloud-sync-button").addEventListener("click", () => void syncCurrentLayout());
document.querySelector("#cloud-load-button").addEventListener("click", () => void loadRemoteLayouts());
document.querySelector("#cloud-logout-button").addEventListener("click", remoteLogout);
document.querySelector("#background-enable-button")?.addEventListener("click", enableBackground);
document.querySelector("#background-edit-button")?.addEventListener("click", toggleBackgroundEdit);
document.querySelector("#background-zoom-in-button")?.addEventListener("click", () => changeBackgroundZoom(1));
document.querySelector("#background-zoom-out-button")?.addEventListener("click", () => changeBackgroundZoom(-1));
document.querySelector("#apply-background-button")?.addEventListener("click", applyBackgroundSettings);
document.querySelector("#current-location-background-button")?.addEventListener("click", useCurrentLocationForBackground);
document.querySelector("#reset-facility-location-button")?.addEventListener("click", () => void resetBackgroundToFacilityLocation());
elements.backgroundOpacity.addEventListener("input", () => {
  const layout = getCurrentLayout();
  if (layout?.background && GSI_PHOTO_SOURCES[layout.background.type]) {
    layout.background.opacity = Number(elements.backgroundOpacity.value);
    const layer = elements.canvas.querySelector(".satellite-layer");
    if (layer) {
      layer.style.opacity = String(layout.background.opacity);
    }
    saveLocal();
  }
});
elements.baseLayerLock?.addEventListener("change", () => {
  render();
});
elements.parkingSnapStrong?.addEventListener("change", () => {
  elements.canvas.querySelectorAll(".snap-guide").forEach((node) => node.remove());
});
elements.siteSnapStrong?.addEventListener("change", () => {
  elements.canvas.querySelectorAll(".snap-guide").forEach((node) => node.remove());
});
elements.gridVisible?.addEventListener("change", () => {
  updateGridAppearance();
});
elements.gridSize?.addEventListener("change", () => {
  updateGridAppearance();
});
elements.orthogonalSnap?.addEventListener("change", () => {
  elements.canvas.querySelectorAll(".snap-guide").forEach((node) => node.remove());
});
elements.prefectureSelect.addEventListener("change", () => changePrefecture());
elements.municipalitySelect?.addEventListener("change", () => changePrefecture(false));
elements.facilitySelect.addEventListener("change", changeFacility);
[elements.name, elements.x, elements.y, elements.rotation, elements.width, elements.height,
  elements.roadDirection, elements.parkingAccessType,
  elements.spaceNumber, elements.spaceGroup, elements.spaceGroupKind,
  elements.spaceType, elements.spaceStatus, elements.spaceMarkingStyle, elements.spaceMarkingColor,
  elements.spaceMarkingWidth, elements.entranceType, elements.publicAccess,
  elements.wheelchairAccessible, elements.guideTarget, elements.buildingId,
  elements.buildingDestination, elements.buildingLabelAutoScale, elements.buildingLabelFontSize,
  elements.roadSignType,
  elements.roadSignRouteNumber, elements.roadSignPrefecture].forEach((control) => {
  control.addEventListener("change", updateSelectedFromForm);
});
elements.buildingObjectId.addEventListener("change", () => {
  elements.buildingDestination.value = "";
  updateSelectedFromForm();
});
elements.buildingLabelFontSize.addEventListener("input", () => {
  elements.buildingLabelFontSizeOutput.value = `${elements.buildingLabelFontSize.value}px`;
  elements.buildingLabelFontSizeOutput.textContent = `${elements.buildingLabelFontSize.value}px`;
});

/* 線の太さはスライダー操作中にも数値を表示する。 */
elements.spaceMarkingWidth.addEventListener("input", () => {
  elements.spaceMarkingWidthOutput.value = `${elements.spaceMarkingWidth.value}px`;
  elements.spaceMarkingWidthOutput.textContent = `${elements.spaceMarkingWidth.value}px`;
});

document.querySelectorAll("[data-adjacent-direction]").forEach((button) => {
  button.addEventListener("click", () => createAdjacentSpaces(button.dataset.adjacentDirection));
});
elements.editorZoomRange.addEventListener("input", () => {
  applyViewScale(Number(elements.editorZoomRange.value) / 100, true);
});
document.querySelector("#editor-zoom-in-button").addEventListener("click", () => changeViewScale(
  state.viewScale < 2 ? 0.25
    : state.viewScale < 8 ? 0.5
      : state.viewScale < 32 ? 2
        : 8,
));
document.querySelector("#editor-zoom-out-button").addEventListener("click", () => changeViewScale(
  -(state.viewScale <= 2 ? 0.25
    : state.viewScale <= 8 ? 0.5
      : state.viewScale <= 32 ? 2
        : 8),
));
document.querySelector("#editor-zoom-fit-button").addEventListener("click", fitViewScale);
document.querySelector("#apply-layout-scale-button")?.addEventListener("click", scaleEntireLayout);

document.querySelector("#rotate-left-button").addEventListener("click", () => rotateSelected(-90));
document.querySelector("#rotate-right-button").addEventListener("click", () => rotateSelected(90));
document.querySelector("#duplicate-button").addEventListener("click", duplicateSelected);
document.querySelector("#delete-button").addEventListener("click", deleteSelected);
document.querySelector("#save-button").addEventListener("click", saveLocal);
document.querySelector("#export-json-button").addEventListener("click", exportJson);
document.querySelector("#export-js-button").addEventListener("click", exportUserJs);
document.querySelector("#import-file").addEventListener("change", async (event) => {
  try {
    await importJson(event.target.files[0]);
  } catch (error) {
    alert(window.AdminI18n?.translate(error.message) || error.message);
  } finally {
    event.target.value = "";
  }
});
[elements.canvasWidth, elements.canvasHeight, elements.canvasScale].forEach((control) => control.addEventListener("change", updateCanvasSettings));
elements.themeButton.addEventListener("click", () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));

document.addEventListener("keydown", (event) => {
  if (event.defaultPrevented || document.body.dataset.adminLocked === "true" ||
      (document.body.dataset.adminMode && document.body.dataset.adminMode !== "map") ||
      state.drag || state.resize || state.vertexDrag || document.querySelector("dialog[open]") || event.target.closest("input,select,textarea,[contenteditable]")) {
    return;
  }
  if (event.key === "Delete" || event.key === "Backspace") {
    event.preventDefault();
    deleteSelected();
    return;
  }
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "d") {
    event.preventDefault();
    duplicateSelected();
    return;
  }
  const item = getSelectedObject();
  if (state.editMode !== "move"
      || !item
      || isObjectLocked(item)
      || !["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(event.key)) {
    return;
  }
  event.preventDefault();
  const step = (event.shiftKey ? .1 : .01) / getLayoutScale(getCurrentLayout());
  if (event.key === "ArrowLeft") item.x -= step;
  if (event.key === "ArrowRight") item.x += step;
  if (event.key === "ArrowUp") item.y -= step;
  if (event.key === "ArrowDown") item.y += step;
  const keyboardPosition = clampObjectPosition(item, item.x, item.y, getCurrentLayout());
  item.x = Math.round(keyboardPosition.x * 100) / 100;
  item.y = Math.round(keyboardPosition.y * 100) / 100;

  const layout = getCurrentLayout();
  if (item.objectType === "roadSign") {
    attachRoadSignToSurface(item, layout);
  }
  if (ROAD_SURFACE_TYPES.has(item.objectType)) {
    syncLinkedRoadSigns(layout);
  }
  syncRoadTrafficControls(layout);
  saveLocal();
  render();
});

restoreLocal();
restoreRemoteSession();
window.ParkingAdminVoice?.setup?.();
window.ParkingAdminVoice?.configure?.(() => ({
  facilities: state.facilities, layouts: state.layouts,
  config: getRemoteConfig(), token: state.remoteAccessToken,
}));
initializeTheme();
initializeFacilities();
render();


/* =========================================================
   カメラ連携の確認画面（管理者専用）
   管理レイアウトとは別テーブルを読み取り、編集内容には触れない。
   利用者への公開は本人が明示してONにするまで変更しない。
   ========================================================= */
const liveMonitor = {
  panel: document.querySelector("#live-monitor-panel"),
  message: document.querySelector("#live-monitor-message"),
  refresh: document.querySelector("#live-monitor-refresh"),
  published: document.querySelector("#live-monitor-published"),
  spaces: document.querySelector("#live-monitor-spaces"),
  completion: document.querySelector("#live-monitor-parking-complete"),
  sessions: document.querySelector("#live-monitor-sessions"),
  filter: document.querySelector("#live-monitor-filter"),
  filterEmpty: document.querySelector("#live-monitor-filter-empty"),
  counters: {
    available: document.querySelector("#live-stat-available"),
    occupied: document.querySelector("#live-stat-occupied"),
    blocked: document.querySelector("#live-stat-blocked"),
    unknown: document.querySelector("#live-stat-unknown"),
  },
};
let liveMonitorLoading = false;
let liveMonitorSequence = 0;

function appendLiveItem(list, message) {
  const item = document.createElement("li");
  item.textContent = message; // データベースの文字列をHTMLとして解釈しない
  list.append(item);
  return item;
}
function setLiveMonitorCounters(counts) {
  for (const [stateName, output] of Object.entries(liveMonitor.counters)) {
    if (output) output.textContent = counts ? String(counts[stateName] ?? 0) : "—";
  }
}
function applyLiveMonitorFilter() {
  const selected = liveMonitor.filter?.value || "all";
  const items = [...(liveMonitor.spaces?.querySelectorAll("li") || [])];
  for (const item of items) {
    item.hidden = selected !== "all" && item.dataset.liveStatus !== selected;
  }
  if (liveMonitor.filterEmpty) {
    liveMonitor.filterEmpty.hidden = !items.length || items.some(item => !item.hidden);
  }
}
function liveMonitorLanguage(ja, en) {
  return document.documentElement.lang === "en" ? en : ja;
}
function liveMonitorPhase(phase) {
  const labels = {
    entering: ["入場確認中", "Entering"], moving: ["移動中", "Moving"],
    parked: ["駐車中", "Parked"], exiting: ["出庫中", "Exiting"],
    exited: ["退出済み", "Exited"], lost: ["追跡できなくなった", "Tracking lost"],
  };
  const [ja, en] = labels[phase] || ["確認できない", "Unknown"];
  return liveMonitorLanguage(ja, en);
}
function liveMonitorStatus(status) {
  const labels = {
    available: ["空き", "Available"], occupied: ["駐車中", "Occupied"],
    blocked: ["障害物あり", "Blocked"], unknown: ["確認できない", "Unknown"],
  };
  const [ja, en] = labels[status] || labels.unknown;
  return liveMonitorLanguage(ja, en);
}
async function liveMonitorFetch(table, select, facilityId) {
  const config = getRemoteConfig();
  const query = "facility_id=eq." + encodeURIComponent(facilityId)
    + "&select=" + encodeURIComponent(select);
  const response = await fetch(config.url + "/rest/v1/" + table + "?" + query, {
    headers: { apikey: config.publishableKey, Authorization: "Bearer " + state.remoteAccessToken },
    cache: "no-store",
    signal: AbortSignal.timeout(8000),
  });
  if (!response.ok) throw new Error("HTTP " + response.status);
  return response.json();
}

/** ライブ情報は4秒間隔。ただし非表示中は通信しない。 */
async function refreshLiveMonitor() {
  if (!liveMonitor.panel?.open || liveMonitorLoading) return;
  const config = getRemoteConfig();
  const facilityId = state.facilityId;
  if (!config.enabled || !state.remoteAccessToken || !facilityId) {
    liveMonitor.message.textContent = liveMonitorLanguage(
      "表示するには「ユーザーアプリへ自動反映」からログインしてください。",
      "Sign in under Sync to user app to view live information.",
    );
    liveMonitor.published.disabled = true;
    liveMonitor.published.checked = false;
    liveMonitor.spaces?.replaceChildren();
    liveMonitor.sessions?.replaceChildren();
    setLiveMonitorCounters(null);
    if (liveMonitor.completion) liveMonitor.completion.textContent = liveMonitorLanguage(
      "現在の駐車状態を確認できません。", "Current parking status is unavailable.");
    if (liveMonitor.filterEmpty) liveMonitor.filterEmpty.hidden = true;
    return;
  }
  liveMonitorLoading = true;
  const seq = ++liveMonitorSequence;
  liveMonitor.message.textContent = liveMonitorLanguage("最新の情報を確認しています…", "Checking live information…");
  try {
    const [visibility, statuses, sessions] = await Promise.all([
      liveMonitorFetch("parking_live_visibility", "is_published", facilityId),
      liveMonitorFetch("parking_live_status", "space_uid,status,source,camera_id,checked_at", facilityId),
      liveMonitorFetch("parking_vehicle_sessions",
        "track_id,phase,space_uid,parked_at,left_space_at,last_seen_at", facilityId),
    ]);
    if (seq !== liveMonitorSequence || facilityId !== state.facilityId) return;
    liveMonitor.published.disabled = !visibility.length;
    liveMonitor.published.checked = visibility[0]?.is_published === true;
    liveMonitor.spaces.replaceChildren();
    liveMonitor.sessions.replaceChildren();

    const statusByUid = new Map(statuses.map(s => [s.space_uid, s]));
    const registered = (getCurrentLayout()?.objects || [])
      .filter(obj => obj.objectType === "parkingSpace");
    const now = Date.now();
    const cameraConfirmed = [];
    const totals = {available:0,occupied:0,blocked:0,unknown:0};
    const ranges=getCurrentLayout()?.cameraRanges;
    for (const object of registered) {
      const owners=(ranges||[]).filter(c=>c.enabled && c.spaces.includes(object.uid));
      const name=mapDisplay.spaceName(object)||object.name||object.uid;
      if(object.cameraCoverage==="outside" || object.status==="unavailable" || (ranges && !owners.length)){
        const outside = appendLiveItem(liveMonitor.spaces,
          name + "：" +
          liveMonitorLanguage("対象外", "Outside camera (not monitored)"));
        outside.dataset.liveStatus="outside";
        outside.classList.add("live-monitor-space-item");
        continue;
      }
      const status = statusByUid.get(object.uid);
      const age = Date.parse(status?.checked_at || "");
      const current = (!ranges || owners.some(c=>c.id===status?.camera_id))
        && (facilityId!=="nikko-test-001"
        || (liveMonitor.published.checked === true
            && status?.source==="recorded_video_demo"))
        && Number.isFinite(age) && age <= now + 5000 && now - age <= 20000;
      const label = current && ["available","occupied","blocked"].includes(status.status)
        ? status.status : "unknown";
      totals[label]++;
      if (label === "occupied") {
        cameraConfirmed.push(name);
      }
      const row = appendLiveItem(liveMonitor.spaces,
        name + "：" + liveMonitorStatus(label) + (owners.length?" · "+owners.map(c=>c.name).join(" / "):""));
      row.dataset.liveStatus = label;
      row.classList.add("live-monitor-space-item");
    }
    setLiveMonitorCounters(totals);
    applyLiveMonitorFilter();
    if (liveMonitor.completion) {
      liveMonitor.completion.textContent = cameraConfirmed.length
        ? liveMonitorLanguage(
            "駐車中：" + cameraConfirmed.join("、")
              + "。利用者本人の確認はユーザーアプリ側で行います。",
            "Camera parking confirmed: " + cameraConfirmed.join(", ")
              + ". The user must verify their own vehicle in the user app.",
          )
        : liveMonitorLanguage(
            "駐車中の車両は検出されていません。",
            "Waiting for parking detection. No space is currently camera-confirmed.",
          );
    }
    if (!registered.length) {
      appendLiveItem(liveMonitor.spaces, liveMonitorLanguage(
        "この施設には登録された駐車枠がありません。", "No parking spaces have been registered.",
      ));
    }
    const order = [...sessions].sort((a, b) =>
      Date.parse(b.last_seen_at || 0) - Date.parse(a.last_seen_at || 0)).slice(0, 15);
    for (const vehicle of order) {
      let elapsed = "";
      if (vehicle.parked_at) {
        const start = Date.parse(vehicle.parked_at);
        // 車を見失った後の時間を、実際に駐車していた時間として加算しない。
        const lastSeen = Date.parse(vehicle.last_seen_at || "");
        const finish = vehicle.left_space_at
          ? Date.parse(vehicle.left_space_at)
          : vehicle.phase === "parked" ? now : lastSeen;
        if (Number.isFinite(start) && Number.isFinite(finish) && finish >= start) {
          const minutes = Math.floor((finish - start) / 60000);
          elapsed = liveMonitorLanguage("・駐車時間 " + minutes + "分",
            " · parked for " + minutes + " min");
        }
      }
      appendLiveItem(liveMonitor.sessions,
        "#" + vehicle.track_id + " " + liveMonitorPhase(vehicle.phase)
        + (vehicle.space_uid ? "・" + vehicle.space_uid : "") + elapsed);
    }
    if (!order.length) appendLiveItem(liveMonitor.sessions,
      liveMonitorLanguage("まだ車両の記録はありません。", "No vehicle records yet."));
    const scopeLabel=ranges?.some(c=>c.enabled && c.spaces.length) ? "監視範囲を設定済み" : "監視範囲が未設定です";
    liveMonitor.message.textContent = liveMonitorLanguage(
      "更新 " + new Date().toLocaleTimeString("ja-JP") + " ・ " + scopeLabel + " ・ " + (visibility[0]?.is_published ? "公開中" : "非公開"),
      "Updated " + new Date().toLocaleTimeString("en-US") + " | " + statuses.length
      + " reported spaces | " + (visibility[0]?.is_published ? "Public" : "Private"),
    );
  } catch {
    if(seq !== liveMonitorSequence || facilityId !== state.facilityId)return;
    // 失敗前に取得した古い状態を「現在の空き」として見せない。
    setLiveMonitorCounters(null);
    liveMonitor.spaces?.replaceChildren();
    liveMonitor.sessions?.replaceChildren();
    liveMonitor.published.disabled = true;
    liveMonitor.published.checked = false;
    if (liveMonitor.completion) liveMonitor.completion.textContent = liveMonitorLanguage(
      "現在の駐車状態を確認できません。", "Current parking status is unavailable.");
    if (liveMonitor.filterEmpty) liveMonitor.filterEmpty.hidden = true;
    liveMonitor.message.textContent = liveMonitorLanguage(
      "情報を取得できません。ログイン・閲覧権限・ネット接続をご確認ください。",
      "Cannot load status. Check sign-in, access rights and network.",
    );
  } finally {
    liveMonitorLoading = false;
  }
}
liveMonitor.panel?.addEventListener("toggle", () => {
  if (liveMonitor.panel.open) void refreshLiveMonitor();
});
liveMonitor.refresh?.addEventListener("click", () => void refreshLiveMonitor());
liveMonitor.filter?.addEventListener("change", applyLiveMonitorFilter);
liveMonitor.published?.addEventListener("change", async () => {
  const facilityId = state.facilityId;
  const enabled = liveMonitor.published.checked;
  if(enabled && !getCurrentLayout()?.cameraRanges?.some(c=>c.enabled && c.spaces.length)){
    liveMonitor.published.checked=false;
    alert(liveMonitorLanguage("先に区画管理で監視範囲を設定してください。","Assign spaces in the map first."));
    return;
  }
  if (enabled && !window.confirm(liveMonitorLanguage(
    "監視範囲に設定した区画の空き状況を公開しますか？",
    "Publish this facility's space availability to everyone? Video and vehicle records remain private.",
  ))) {
    liveMonitor.published.checked = false;
    return;
  }
  liveMonitor.published.disabled = true;
  try {
    const config = getRemoteConfig();
    const url = config.url + "/rest/v1/parking_live_visibility?facility_id=eq."
      + encodeURIComponent(facilityId);
    const response = await fetch(url, {
      method: "PATCH",
      headers: {
        apikey: config.publishableKey,
        Authorization: "Bearer " + state.remoteAccessToken,
        "Content-Type": "application/json",
        Prefer: "return=representation",
      },
      body: JSON.stringify({ is_published: enabled, updated_at: new Date().toISOString() }),
      signal: AbortSignal.timeout(8000),
    });
    const rows = response.ok ? await response.json() : [];
    if (!response.ok || !rows.length) throw new Error("Failed to change visibility");
  } catch {
    liveMonitor.message.textContent = liveMonitorLanguage(
      "公開設定を変更できませんでした。管理者権限を確認してください。",
      "Could not change visibility. Check administrator permissions.",
    );
  } finally {
    liveMonitorLoading = false;
    void refreshLiveMonitor();
  }
});
window.setInterval(() => {
  if (liveMonitor.panel?.open && !document.hidden) void refreshLiveMonitor();
}, 4000);

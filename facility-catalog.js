"use strict";
const REGION_PREFECTURES = Object.freeze(["北海道","青森県","岩手県","宮城県","秋田県","山形県","福島県","茨城県","栃木県","群馬県","埼玉県","千葉県","東京都","神奈川県","新潟県","富山県","石川県","福井県","山梨県","長野県","岐阜県","静岡県","愛知県","三重県","滋賀県","京都府","大阪府","兵庫県","奈良県","和歌山県","鳥取県","島根県","岡山県","広島県","山口県","徳島県","香川県","愛媛県","高知県","福岡県","佐賀県","長崎県","熊本県","大分県","宮崎県","鹿児島県","沖縄県"]);
const REGION_MUNICIPALITIES = Object.freeze({"岡山県":["岡山市","倉敷市","津山市","玉野市","笠岡市","井原市","総社市","高梁市","新見市","備前市","瀬戸内市","赤磐市","真庭市","美作市","浅口市","和気町","早島町","里庄町","矢掛町","新庄村","鏡野町","勝央町","奈義町","西粟倉村","久米南町","美咲町","吉備中央町"],"栃木県":["宇都宮市","足利市","栃木市","佐野市","鹿沼市","日光市","小山市","真岡市","大田原市","矢板市","那須塩原市","さくら市","那須烏山市","下野市","上三川町","益子町","茂木町","市貝町","芳賀町","壬生町","野木町","塩谷町","高根沢町","那須町","那珂川町"]});
const regionMunicipality = facility => (facility?.municipality || "").split("（")[0];

window.ADMIN_FACILITY_CATALOG = {
  "metadata": {
    "total": 12,
    "researchTargetCount": 10,
    "activeResearchSampleCount": 10,
    "archivedCandidateCount": 0,
    "testFacilityCount": 2,
    "recordedExperimentCount": 1,
    "prefectures": 2,
    "note": "岡山県の研究対象10施設、自宅実験用1施設、道の駅日光録画実験1施設。大学正門は画面側で追加。",
    "locationAuditDate": "2026-09-28",
    "locationVerifiedCount": 10,
    "fixedCoordinateCount": 7,
    "parkingSelectionAuditDate": "2026-09-29",
    "okayamaSmallParkingCount": 8,
    "okayamaRetainedLargeStoreCount": 2
  },
  "facilities": [
    {
      "id": "home-test-001",
      "name": "実験用駐車場（自宅駐車場リアルタイム用）",
      "prefecture": "岡山県",
      "municipality": "岡山市",
      "address": "岡山県岡山市北区（自宅テスト用・詳細非公開）",
      "category": "experiment",
      "locationVerified": false,
      "coordinateSource": "利用端末の現在地から登録。正確な座標は公開リポジトリ・Supabaseへ保存しない",
      "operatingStatus": "active",
      "layoutId": "home-test-001",
      "targetBuildingId": null,
      "isDemo": false,
      "isPrivateTest": true,
      "requiresLocalCalibration": true
    },
    {
      "id": "nikko-test-001",
      "operations": {
        "hoursLabel": "現地参考：ニコニコマルシェ9:00–18:00（第3火曜休）",
        "weeklyHours": null,
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://www.nikko-honjin.jp/access/",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "official",
        "notes": "録画実験用の仮想所在地。実店舗の営業時間で研究用映像を営業・休業判定しない。第3駐車場は18:00–9:00閉鎖"
      },
      "name": "道の駅日光 日光街道ニコニコ本陣",
      "displayName": "道の駅日光（録画実験）",
      "prefecture": "栃木県",
      "municipality": "日光市（実験地点は現在地）",
      "address": "現在地（録画実験用・実際の施設所在地ではありません）",
      "category": "roadside-station",
      "locationVerified": false,
      "coordinateSource": "利用端末の現在地を実験地点として個別に登録。実施設の位置ではない",
      "operatingStatus": "active",
      "layoutId": "nikko-test-001",
      "targetBuildingId": null,
      "isDemo": false,
      "isPrivateTest": true,
      "requiresLocalCalibration": true,
      "isRecordedExperiment": true,
      "recordedCameraId": "nikko-recording-01",
      "statusNote": "過去の録画を使う実験施設。映像に映る区画だけを判定し、現在の空き情報として扱いません"
    },
    {
      "id": "target_021",
      "operations": {
        "hoursLabel": "24時間営業",
        "weeklyHours": {
          "0": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "1": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "2": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "3": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "4": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "5": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "6": [
            [
              "00:00",
              "00:00"
            ]
          ]
        },
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://www.the-fuji.com/store/okayama/",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "official"
      },
      "name": "マルナカ 中井町店",
      "prefecture": "岡山県",
      "municipality": "岡山市",
      "address": "岡山県岡山市北区中井町1丁目280-2",
      "category": "supermarket",
      "latitude": 34.6818257,
      "longitude": 133.9286279,
      "parkingCapacity": 12,
      "locationVerified": true,
      "locationVerificationDate": "2026-09-28",
      "locationSource": "フジ公式店舗情報",
      "locationSourceUrl": "https://www.the-fuji.com/mv/store/category/okayama/",
      "coordinateSource": "Yahoo!マップ地点（公式住所照合）",
      "operatingStatus": "active",
      "layoutId": "target_021",
      "targetBuildingId": null,
      "isDemo": false,
      "sampleRole": "small-medium-core"
    },
    {
      "id": "target_022",
      "operations": {
        "hoursLabel": "7:00–24:00（施設内テナントは別）",
        "weeklyHours": {
          "0": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "1": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "2": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "3": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "4": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "5": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "6": [
            [
              "07:00",
              "00:00"
            ]
          ]
        },
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://job-gear.net/daikokuten2/AC0322291737/MDkyujin_d.htm",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "official",
        "notes": "運営会社の採用情報で確認。ユニクロ・GUなど施設内の他店舗へは適用しない"
      },
      "name": "ラ・ムー 岡山中央店",
      "displayName": "ラ・ムータウン岡山中央",
      "prefecture": "岡山県",
      "municipality": "岡山市",
      "address": "岡山県岡山市北区中井町2丁目5番61号",
      "category": "shopping-center",
      "latitude": 34.6841837,
      "longitude": 133.9332219,
      "locationVerified": true,
      "locationVerificationDate": "2026-09-28",
      "locationSource": "大黒天物産公式店舗情報・公的資料",
      "locationSourceUrl": "https://www.dkt-s.com/brand.html",
      "coordinateSource": "Yahoo!マップ地点（公式住所照合）",
      "operatingStatus": "active",
      "facilityRevision": 3,
      "replacementReason": "研究対象見直し後も比較対象として残すため再登録",
      "layoutId": "target_022",
      "targetBuildingId": null,
      "destinations": [
        {
          "buildingId": "lamu_okayama_chuo",
          "name": "ラ・ムー 岡山中央店",
          "sourceUrl": "https://www.dkt-s.com/map.html?id=371",
          "id": "lamu",
          "buildingAliases": [
            "building_lamu"
          ]
        },
        {
          "buildingId": "uniqlo_okayama_okakita",
          "name": "ユニクロ 岡山岡北店",
          "sourceUrl": "https://map.uniqlo.com/jp/ja/detail/10101688",
          "id": "uniqlo",
          "buildingAliases": [
            "building_uniqlo"
          ]
        },
        {
          "buildingId": "gu_okayama_okakita",
          "name": "ジーユー 岡山岡北店",
          "sourceUrl": "https://map.gu-global.com/jp/ja/detail/10100988",
          "id": "gu",
          "buildingAliases": [
            "building_gu"
          ]
        },
        {
          "buildingId": "jins_okayama_okakita",
          "name": "JINS 岡山岡北店",
          "sourceUrl": "https://store-jp.jins.com/b/jins/info/20471/",
          "id": "jins"
        },
        {
          "buildingId": "zagzag_kohoku",
          "name": "ザグザグ岡北店",
          "sourceUrl": "https://www.zagzag.co.jp/shops/kouhoku/",
          "id": "zagzag",
          "buildingAliases": [
            "building_zagzag"
          ]
        },
        {
          "buildingId": "daiso_okayama_okakita",
          "name": "ダイソー 岡山岡北店",
          "id": "daiso",
          "buildingAliases": [
            "building_daiso"
          ]
        },
        {
          "buildingId": "nishimatsuya_okayama_okakita",
          "name": "西松屋 岡山岡北店",
          "sourceUrl": "https://www.24028.jp/tenpo/detail.php?cid=33&doc=1035",
          "id": "nishimatsuya",
          "buildingAliases": [
            "building_nishimatsuya"
          ]
        }
      ],
      "isDemo": false,
      "sampleRole": "large-comparison",
      "siteType": "compound"
    },
    {
      "id": "target_023",
      "operations": {
        "hoursLabel": "24時間営業（ドラッグ9:00–21:00）",
        "weeklyHours": {
          "0": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "1": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "2": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "3": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "4": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "5": [
            [
              "00:00",
              "00:00"
            ]
          ],
          "6": [
            [
              "00:00",
              "00:00"
            ]
          ]
        },
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://www.trial-net.co.jp/shops/763/",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "official",
        "notes": "ドラッグ売場9:00–21:00",
        "specialClosures": [
          {
            "start": "2026-11-10T22:00:00+09:00",
            "end": "2026-11-11T09:30:00+09:00",
            "reason": "棚卸のため臨時休業"
          }
        ]
      },
      "name": "トライアル 岡山豊浜店",
      "prefecture": "岡山県",
      "municipality": "岡山市",
      "address": "岡山県岡山市南区豊浜町13番68号",
      "category": "supermarket",
      "latitude": 34.63085566541993,
      "longitude": 133.93570388945932,
      "locationVerified": true,
      "locationVerificationDate": "2026-09-28",
      "locationSource": "TRIAL公式店舗情報",
      "locationSourceUrl": "https://www.trial-net.co.jp/shops/",
      "coordinateSource": "公式MAP座標",
      "operatingStatus": "active",
      "facilityRevision": 3,
      "replacementReason": "研究対象見直し後も比較対象として残すため再登録",
      "layoutId": "target_023",
      "targetBuildingId": null,
      "isDemo": false
    },
    {
      "id": "target_024",
      "operations": {
        "hoursLabel": "8:00–23:00",
        "weeklyHours": {
          "0": [
            [
              "08:00",
              "23:00"
            ]
          ],
          "1": [
            [
              "08:00",
              "23:00"
            ]
          ],
          "2": [
            [
              "08:00",
              "23:00"
            ]
          ],
          "3": [
            [
              "08:00",
              "23:00"
            ]
          ],
          "4": [
            [
              "08:00",
              "23:00"
            ]
          ],
          "5": [
            [
              "08:00",
              "23:00"
            ]
          ],
          "6": [
            [
              "08:00",
              "23:00"
            ]
          ]
        },
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://www.the-fuji.com/store/okayama/",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "official"
      },
      "name": "マルナカ 芳田店",
      "prefecture": "岡山県",
      "municipality": "岡山市",
      "address": "岡山県岡山市南区西市120-6",
      "category": "supermarket",
      "latitude": 34.6295918,
      "longitude": 133.9053729,
      "parkingCapacity": 36,
      "locationVerified": true,
      "locationVerificationDate": "2026-09-28",
      "locationSource": "フジ公式店舗情報",
      "locationSourceUrl": "https://www.the-fuji.com/mv/store/category/okayama/",
      "coordinateSource": "MapFan地点（公式住所照合）",
      "operatingStatus": "active",
      "facilityRevision": 2,
      "replacementReason": "国土地理院空中写真で店舗が確認しにくい新規開業店を外し、小規模駐車場へ置換（旧：カインズ 岡山南店）",
      "layoutId": "target_024",
      "targetBuildingId": null,
      "isDemo": false
    },
    {
      "id": "target_025",
      "operations": {
        "hoursLabel": "10:00–22:00",
        "weeklyHours": {
          "0": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "1": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "2": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "3": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "4": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "5": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "6": [
            [
              "10:00",
              "22:00"
            ]
          ]
        },
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://www.the-fuji.com/mv/store/shop/okayama/m_soja.php",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "official"
      },
      "name": "マルナカ 総社店",
      "prefecture": "岡山県",
      "municipality": "総社市",
      "address": "岡山県総社市総社2丁目2-29",
      "category": "supermarket",
      "latitude": 34.6740105,
      "longitude": 133.7517838,
      "parkingCapacity": 39,
      "locationVerified": true,
      "locationVerificationDate": "2026-09-28",
      "locationSource": "フジ公式店舗情報",
      "locationSourceUrl": "https://www.the-fuji.com/mv/store/category/okayama/",
      "coordinateSource": "MapFan地点（公式住所照合）",
      "operatingStatus": "active",
      "facilityRevision": 2,
      "replacementReason": "研究対象を小規模駐車場中心へ見直したため置換（旧：マルナカ マスカット店）",
      "layoutId": "target_025",
      "targetBuildingId": null,
      "isDemo": false
    },
    {
      "id": "target_026",
      "operations": {
        "hoursLabel": "7:00–24:00",
        "weeklyHours": {
          "0": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "1": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "2": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "3": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "4": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "5": [
            [
              "07:00",
              "00:00"
            ]
          ],
          "6": [
            [
              "07:00",
              "00:00"
            ]
          ]
        },
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://www.the-fuji.com/store/okayama/",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "official"
      },
      "name": "マルナカ 大元店",
      "prefecture": "岡山県",
      "municipality": "岡山市",
      "address": "岡山県岡山市北区西古松2丁目1-104",
      "category": "supermarket",
      "latitude": 34.6466527,
      "longitude": 133.9104641,
      "parkingCapacity": 41,
      "locationVerified": true,
      "locationVerificationDate": "2026-09-28",
      "locationSource": "フジ公式店舗情報",
      "locationSourceUrl": "https://www.the-fuji.com/mv/store/category/okayama/",
      "coordinateSource": "MapFan地点（公式住所照合）",
      "operatingStatus": "active",
      "facilityRevision": 2,
      "replacementReason": "研究対象を小規模駐車場中心へ見直したため置換（旧：マルナカ 山陽店）",
      "layoutId": "target_026",
      "targetBuildingId": null,
      "isDemo": false
    },
    {
      "id": "target_027",
      "operations": {
        "hoursLabel": "10:00–22:00",
        "weeklyHours": {
          "0": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "1": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "2": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "3": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "4": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "5": [
            [
              "10:00",
              "22:00"
            ]
          ],
          "6": [
            [
              "10:00",
              "22:00"
            ]
          ]
        },
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://www.the-fuji.com/store/okayama/",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "official"
      },
      "name": "マルナカ 雄町店",
      "prefecture": "岡山県",
      "municipality": "岡山市",
      "address": "岡山県岡山市中区雄町153-5",
      "category": "supermarket",
      "latitude": 34.6847823,
      "longitude": 133.9702731,
      "parkingCapacity": 58,
      "locationVerified": true,
      "locationVerificationDate": "2026-09-28",
      "locationSource": "フジ公式店舗情報",
      "locationSourceUrl": "https://www.the-fuji.com/mv/store/category/okayama/",
      "coordinateSource": "MapFan地点（公式住所照合）",
      "operatingStatus": "active",
      "facilityRevision": 2,
      "replacementReason": "研究対象を小規模駐車場中心へ見直したため置換（旧：MrMax 岡山西店）",
      "layoutId": "target_027",
      "targetBuildingId": null,
      "isDemo": false
    },
    {
      "id": "target_028",
      "operations": {
        "hoursLabel": "10:00–21:00",
        "weeklyHours": {
          "0": [
            [
              "10:00",
              "21:00"
            ]
          ],
          "1": [
            [
              "10:00",
              "21:00"
            ]
          ],
          "2": [
            [
              "10:00",
              "21:00"
            ]
          ],
          "3": [
            [
              "10:00",
              "21:00"
            ]
          ],
          "4": [
            [
              "10:00",
              "21:00"
            ]
          ],
          "5": [
            [
              "10:00",
              "21:00"
            ]
          ],
          "6": [
            [
              "10:00",
              "21:00"
            ]
          ]
        },
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://www.shufoo.net/pntweb/shopDetail/853123/55463252971452/",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "secondary",
        "notes": "2026年10月15日〜29日の店舗広告と住所一致"
      },
      "name": "ドラッグストアコスモス 津高店",
      "prefecture": "岡山県",
      "municipality": "岡山市",
      "address": "岡山県岡山市北区横井上226",
      "category": "drugstore",
      "locationVerified": true,
      "locationVerificationDate": "2026-09-29",
      "locationSource": "公開店舗情報・施設公式情報で住所確認",
      "coordinateSource": "確認済み住所から国土地理院住所検索",
      "operatingStatus": "active",
      "facilityRevision": 4,
      "replacementReason": "大型駐車場偏重を避け、200台以内を目安に施設種別を多様化",
      "sampleRole": "small-medium-diverse",
      "layoutId": "target_028",
      "targetBuildingId": null,
      "isDemo": false
    },
    {
      "id": "target_029",
      "operations": {
        "hoursLabel": "8:00–23:30",
        "weeklyHours": {
          "0": [
            [
              "08:00",
              "23:30"
            ]
          ],
          "1": [
            [
              "08:00",
              "23:30"
            ]
          ],
          "2": [
            [
              "08:00",
              "23:30"
            ]
          ],
          "3": [
            [
              "08:00",
              "23:30"
            ]
          ],
          "4": [
            [
              "08:00",
              "23:30"
            ]
          ],
          "5": [
            [
              "08:00",
              "23:30"
            ]
          ],
          "6": [
            [
              "08:00",
              "23:30"
            ]
          ]
        },
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://store-info.skylark.co.jp/gusto/map/011956/",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "official"
      },
      "name": "ガスト 岡山下中野店",
      "prefecture": "岡山県",
      "municipality": "岡山市",
      "address": "岡山県岡山市北区下中野466-3",
      "category": "restaurant",
      "locationVerified": true,
      "locationVerificationDate": "2026-09-29",
      "locationSource": "公開店舗情報・施設公式情報で住所確認",
      "coordinateSource": "確認済み住所から国土地理院住所検索",
      "operatingStatus": "active",
      "facilityRevision": 4,
      "replacementReason": "大型駐車場偏重を避け、200台以内を目安に施設種別を多様化",
      "sampleRole": "small-medium-diverse",
      "layoutId": "target_029",
      "targetBuildingId": null,
      "isDemo": false
    },
    {
      "id": "target_030",
      "operations": {
        "hoursLabel": "売店9:30–18:00／食堂11:00–14:00（土日祝15:00まで）・第1月曜休",
        "weeklyHours": null,
        "timeZone": "Asia/Tokyo",
        "sourceUrl": "https://www.okayama-kanko.jp/spot/detail_10567.html",
        "hoursVerifiedAt": "2026-10-28",
        "hoursVerification": "official",
        "notes": "毎月第1月曜（祝日なら翌日）と12/31–1/2休。月次定休は現行判定機能で未対応のため、営業時間は参考表示に限定"
      },
      "name": "道の駅 久米の里",
      "prefecture": "岡山県",
      "municipality": "津山市",
      "address": "岡山県津山市宮尾563-1",
      "category": "roadside-station",
      "parkingCapacity": 46,
      "locationVerified": true,
      "locationVerificationDate": "2026-09-29",
      "locationSource": "公開店舗情報・施設公式情報で住所確認",
      "coordinateSource": "確認済み住所から国土地理院住所検索",
      "operatingStatus": "active",
      "facilityRevision": 4,
      "replacementReason": "大型駐車場偏重を避け、200台以内を目安に施設種別を多様化",
      "sampleRole": "small-medium-diverse",
      "layoutId": "target_030",
      "targetBuildingId": null,
      "isDemo": false
    }
  ]
};

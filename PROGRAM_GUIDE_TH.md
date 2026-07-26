# คู่มือการทำงาน: Service Problem dropdown exporter

## โปรแกรมนี้ทำอะไร

โปรแกรมดึงข้อมูลตัวเลือก (dropdown/autocomplete) ที่ใช้ในหน้าจอ **Service Problem** ของระบบ Tracking ออกมาเป็น JSON โดยทำงานใน Chrome ที่ผู้ใช้ล็อกอินไว้แล้ว

ข้อมูลตัวเลือกไม่ได้ติดมากับ HTML หน้าแรก จึงไม่สามารถอ่านจากไฟล์ HTML หรือหน้า Service Details เพียงอย่างเดียวได้ โปรแกรมจะเรียก API ของเว็บแบบ `GET` ตามลำดับการพึ่งพาของ dropdown แล้วเก็บคำตอบดิบทั้งหมดไว้

โปรแกรมมี 2 วิธีที่ให้ผลลัพธ์โครงสร้างเดียวกัน

| วิธี | ไฟล์ | เหมาะเมื่อ |
| --- | --- | --- |
| Chrome DevTools Snippet | `service_problem_exporter.js` | ผู้ใช้ล็อกอิน Chrome อยู่แล้ว และต้องการรันโดยไม่ใช้ Python |
| Python + Selenium | `scrape_service_problem_dropdowns.py` หรือ `run_scraper.cmd` | ต้องการเปิด Chrome ใหม่, ตั้ง timeout/delay หรือ resume จาก cache |

ทั้งสองวิธี **ไม่กรอก ไม่เลือก และไม่ submit ฟอร์ม**; เรียกเฉพาะ `GET` และดาวน์โหลด/เขียน JSON ในเครื่อง

## ภาพรวมการทำงาน

```mermaid
flowchart TD
    A[Service Details page\nSERVICE_NO] --> B[ล็อกอินใน Chrome]
    B --> C{มี SITE_ID\nในหน้าปัจจุบันหรือไม่}
    C -- มี --> D[อ่าน #SITE_ID]
    C -- ไม่มี --> E[เปิด Service Problem Create page\nเพื่ออ่าน #SITE_ID]
    E --> D
    D --> F[เรียก GET APIs\nตาม dependency]
    F --> G[เก็บคำตอบดิบใน memory/cache]
    G --> H[ประกอบผลลัพธ์เป็น JSON]
    H --> I[service_problem_dropdowns_full.json]
```

`SERVICE_NO` ใช้เปิดหน้ารายละเอียดงาน เช่น `OILPM260718055` ส่วน `SITE_ID` เป็นค่าหลักที่ใช้ค้นหา Functional Location

## Flow ของข้อมูลและ API

```mermaid
flowchart LR
    SITE[SITE_ID] --> FL[GET GetFunctionalLoc\nq=O-SS, site_id=SITE_ID]
    FL --> FLRow[Functional Location: TPLNR]
    FLRow --> EQ[GET GetEquipment\nq=TPLNR]

    PT[GET GetPROBLEM_TYPE\nq=xxnl] --> PTCode[PROBLEM_TYPE]
    PTCode --> OP[GET GetPROBLEM_RESOLVE\nq=PROBLEM_TYPE]
    OP --> Obj[Object Part row\nDAMAGE]
    Obj --> Resolve[GET GetPROBLEM_RESOLVE\nq=DAMAGE]
    Obj --> Detail[GET GetPROBLEM_DETAIL\nq=DAMAGE]
    Obj --> Cause[GET GetPROBLEM_CAUSE\nq=DAMAGE]
    Obj --> Activity[GET GetPROBLEM_RESOLVE_DETAILS\nq=DAMAGE]
```

> ชื่อ `DAMAGE` ใน API response คือ key ที่สคริปต์ใช้อ้างอิงต่อไป แม้หน้าจออาจแสดงชื่อ dropdown ว่า Object Part, Damage, Cause หรือ Activity. จึงควรเก็บทั้งข้อความที่แสดงและ field/ID ดิบจาก API เสมอ

### ลำดับที่สคริปต์เรียกจริง

1. `GET /oilpm/Services/GetFunctionalLoc?q=O-SS&site_id={SITE_ID}`
2. สำหรับแต่ละ Functional Location: `GET /oilpm/Services/GetEquipment?q={TPLNR}`
3. `GET /oilpm/Services/GetPROBLEM_TYPE?q=xxnl`
4. สำหรับแต่ละ `PROBLEM_TYPE`: `GET /oilpm/Services/GetPROBLEM_RESOLVE?q={PROBLEM_TYPE}`
5. สำหรับแต่ละ Object Part ที่ได้มา โดยใช้ `DAMAGE` เป็น key:
   - `GET /oilpm/Services/GetPROBLEM_RESOLVE?q={DAMAGE}`
   - `GET /oilpm/Services/GetPROBLEM_DETAIL?q={DAMAGE}`
   - `GET /oilpm/Services/GetPROBLEM_CAUSE?q={DAMAGE}`
   - `GET /oilpm/Services/GetPROBLEM_RESOLVE_DETAILS?q={DAMAGE}`

เนื่องจากข้อ 2 และ 5 เป็นการวนตามจำนวนผลลัพธ์ จำนวน request จึงไม่ตายตัว

## จุดในโค้ดที่เรียก API ตาม dependency

ให้เริ่มอ่านที่ฟังก์ชัน `crawl()` เพราะเป็นส่วนที่กำหนดว่า **ต้องเรียก API อะไรก่อนและเอาค่าจาก response ไหนไปเรียกต่อ** ส่วน `ApiReader` เป็นชั้นกลางที่ส่ง `GET` จริงผ่าน Chrome ที่ล็อกอินอยู่

### Python: `scrape_service_problem_dropdowns.py`

| Flow ของข้อมูล | จุดในโค้ด | การทำงาน |
| --- | --- | --- |
| `SITE_ID` → Functional Location | `crawl()` บรรทัด 152–153 | `reader.get("/oilpm/Services/GetFunctionalLoc", q="O-SS", site_id=site_id)` |
| Functional Location (`TPLNR`) → Equipment | บรรทัด 160–170 | วนทุกแถว Functional Location แล้วส่ง `TPLNR` เป็น `q` ให้ `GetEquipment` |
| เริ่มต้น Problem Type | บรรทัด 154–158 | เรียก `GetPROBLEM_TYPE?q=xxnl` และเก็บไว้ใน `result["problem_types"]` |
| Problem Type → Object Part | บรรทัด 176–182 | วนทุก `PROBLEM_TYPE` แล้วเรียก `GetPROBLEM_RESOLVE?q={PROBLEM_TYPE}` |
| Object Part (`DAMAGE`) → รายการต่อเนื่อง | บรรทัด 184–212 | อ่าน `object_part["DAMAGE"]` เป็น `damage_key` แล้วเรียก API ที่ขึ้นกับ key นี้ |
| ส่ง HTTP request จริง | `ApiReader._read_once()` บรรทัด 61–109 | สร้าง URL และใช้ JavaScript `fetch` ด้วย `method: 'GET'` และ `credentials: 'same-origin'` |
| กันการเรียกซ้ำ, retry, cache | `ApiReader.get()` บรรทัด 111–136 | คืนค่าจาก cache หากมี; หากยังไม่มีจึงเรียก `_read_once()` และ retry เมื่อผิดพลาด |

แก่นของ dependency อยู่ที่บรรทัดนี้:

```python
for object_part in object_parts:
    damage_key = text(object_part.get("DAMAGE"))
    damage_details = reader.get("/oilpm/Services/GetPROBLEM_DETAIL", q=damage_key)
```

กล่าวคือ **ต้องได้ Object Part ก่อน จึงจะได้ `DAMAGE` key และจึงดึง Damage Detail / Cause Detail / Activity Detail ได้**

### JavaScript: `service_problem_exporter.js`

หากเลือกใช้ DevTools Snippet ให้ดูฟังก์ชัน `crawl(siteId)` บรรทัด 69–111 ซึ่งมี flow เดียวกับ Python:

| จุด | บรรทัด | หน้าที่ |
| --- | --- | --- |
| `getJson()` | 20–53 | ส่ง `fetch` แบบ `GET`, ใช้ session Chrome, retry และ cache |
| `getSiteId()` | 55–67 | อ่าน `#SITE_ID`; ถ้าไม่มีจะโหลดหน้า Create เพื่ออ่านค่า |
| `crawl(siteId)` | 69–111 | เรียก API และวนตาม Functional Location, Problem Type, Object Part และ `DAMAGE` |
| `DAMAGE` dependency | 91–103 | นำ `objectPart.DAMAGE` ไปเป็น `q` ของ API รายละเอียดทั้งหมด |

> Python และ JavaScript ไม่ควรรันพร้อมกันเพื่อดึงชุดเดียวกัน เพราะจะทำให้เรียก API ซ้ำโดยไม่จำเป็น ให้เลือกเพียงวิธีเดียวต่อการ export หนึ่งครั้ง

## การพึ่งพาของ dropdown

```mermaid
sequenceDiagram
    participant U as ผู้ใช้/Chrome
    participant S as Service Details
    participant P as Service Problem APIs
    participant X as Exporter

    U->>S: เปิดงานและล็อกอิน
    X->>S: อ่าน SITE_ID (หรือโหลด Create page)
    X->>P: GetFunctionalLoc(SITE_ID)
    P-->>X: Functional Locations
    loop ทุก TPLNR
        X->>P: GetEquipment(TPLNR)
        P-->>X: Equipment
    end
    X->>P: GetPROBLEM_TYPE(xxnl)
    P-->>X: Problem Types
    loop ทุก PROBLEM_TYPE และ Object Part
        X->>P: GetPROBLEM_RESOLVE(PROBLEM_TYPE)
        P-->>X: Object Parts
        X->>P: GET APIs ด้วย DAMAGE key
        P-->>X: Resolve / Detail / Cause / Activity details
    end
    X->>X: เขียน JSON และ cache
```

## จำเป็นต้องสกัดค่าจากเว็บก่อนหรือไม่?

**จำเป็นสำหรับการ export ข้อมูลล่าสุดและครบถ้วน** เพราะรายการ dropdown ถูกโหลดจาก API แบบ on-demand และต้องใช้ session ที่ล็อกอินแล้ว

ไม่จำเป็นต้องเปิด DevTools แล้วกด `GET` ทีละรายการด้วยตนเอง: ทั้ง `service_problem_exporter.js` และ Python จะสกัด `SITE_ID` แล้วเรียก `GET` ให้เองตาม flow ข้างต้น

ไฟล์ตัวอย่างที่มีอยู่มีบทบาทต่างกันดังนี้:

| ไฟล์ | ใช้ทำอะไร | แทนการดึง live ได้หรือไม่ |
| --- | --- | --- |
| `OILPM260718055.json` | ข้อมูลงาน Service Details ที่สกัดไว้แล้ว | ไม่ได้; ไม่มีรายการ dropdown เต็มชุด |
| `OILPM260718055_service_problem_dropdowns.json` | ตัวอย่าง dependency/ตัวเลือกบางส่วนของงานหนึ่ง | ไม่ได้; เป็น snapshot ไม่ใช่ผล export เต็มและอาจเก่า |
| `service_problem_dropdowns_full.json` | ผลลัพธ์เต็มที่โปรแกรมสร้าง | ใช้ offline ได้ จนกว่าจะต้อง refresh ข้อมูล |

สรุป: หากต้องการนำรายการไปใช้กับงาน/สถานีเดิมแบบ offline ใช้ไฟล์ผล export เดิมได้ แต่หากเปลี่ยน `SITE_ID`, ต้องการตัวเลือกใหม่ หรือข้อมูลบนเว็บอาจเปลี่ยน ให้รัน exporter เพื่อดึงจากเว็บอีกครั้ง

## วิธีรันที่แนะนำ

จากโฟลเดอร์โปรเจกต์:

```powershell
.\run_scraper.cmd
```

1. Chrome จะเปิดหน้ารายละเอียดงานตาม `SERVICE_NO` ที่ตั้งไว้ในสคริปต์
2. ล็อกอินระบบ Tracking ตามปกติ
3. กลับมาที่หน้าต่างคำสั่ง แล้วกด Enter
4. รอให้ดึงข้อมูลจบ จะได้ `service_problem_dropdowns_full.json`

ตัวเลือกที่ใช้บ่อย:

```powershell
.\run_scraper.cmd --delay 0.5 --timeout 30
.\run_scraper.cmd --site-id OILPM30051853
.\run_scraper.cmd --output my_dropdowns.json
```

การหยุดด้วย `Ctrl+C` ปลอดภัย: โปรแกรมเก็บ cache ในไฟล์ `<ชื่อ-output>.cache.json` และจะใช้ข้อมูลเดิมต่อเมื่อรันซ้ำ. หากต้องการดึงใหม่ทั้งหมด ใช้ `--no-resume`

## โครงสร้างผลลัพธ์

```text
service_problem_dropdowns_full.json
├─ exported_at_utc       เวลาที่ export
├─ service_url           URL ที่ใช้กับ session
└─ data
   ├─ site_id
   ├─ functional_locations[]
   │  ├─ functional_location (raw API row)
   │  └─ equipment[]
   ├─ problem_types[] (raw API rows)
   └─ problem_type_dependencies[]
      ├─ problem_type
      └─ object_parts[]
         ├─ object_part
         ├─ damage_key
         ├─ damage_and_cause_and_activity_options
         ├─ damage_details
         ├─ cause_details
         └─ activity_details
```

ค่าดิบต่าง ๆ เช่น `PROBLEM_TYPE`, `PROBLEM_RESOLVE_ID`, `DAMAGE`, `PROB_DETAIL_ID`, `PROB_CAUSE_ID` และ `PROB_RESOLVE_DETAIL_ID` ถูกเก็บไว้ตามที่ API ส่งกลับมา เพื่อใช้สร้าง mapping หรือเติมฟอร์มในระบบอื่นภายหลัง

## ข้อควรทราบ

- ต้องมีสิทธิ์และ session ของระบบ Tracking ที่ใช้งานได้
- API เป็น same-origin request; การเปิด URL API ตรง ๆ โดยไม่มี session มักได้หน้า login หรือ error
- `GET` ไม่ได้แปลว่าไม่ต้องล็อกอิน: เป็น read-only request แต่ยังต้องมี cookie/session
- อย่าใช้ผลจาก snapshot เดียวเป็น master data ถาวร หากรายการบนระบบมีการแก้ไข

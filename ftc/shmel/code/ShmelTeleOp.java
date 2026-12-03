package org.firstinspires.ftc.teamcode;

import android.graphics.Color;

import com.qualcomm.hardware.limelightvision.LLResult;
import com.qualcomm.hardware.limelightvision.Limelight3A;
import com.qualcomm.hardware.lynx.LynxModule;
import com.qualcomm.hardware.rev.RevHubOrientationOnRobot;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;
import com.qualcomm.robotcore.eventloop.opmode.TeleOp;
import com.qualcomm.robotcore.hardware.DcMotor;
import com.qualcomm.robotcore.hardware.DcMotorEx;
import com.qualcomm.robotcore.hardware.DcMotorSimple;
import com.qualcomm.robotcore.hardware.DistanceSensor;
import com.qualcomm.robotcore.hardware.IMU;
import com.qualcomm.robotcore.hardware.Servo;
import com.qualcomm.robotcore.util.ElapsedTime;
import com.qualcomm.robotcore.util.Range;

import org.firstinspires.ftc.robotcore.external.navigation.AngleUnit;
import org.firstinspires.ftc.robotcore.external.navigation.DistanceUnit;

import java.util.List;

/**
 * «ШМЕЛЬ» v3 — TeleOp для FTC BIOBUZZ 2026-27: закрытая поворотная турель.
 *
 * Конфигурация (Driver Hub → Configure Robot), имена должны совпадать:
 *   Control Hub   Motor 0 "lf", Motor 1 "lb", Motor 2 "rf", Motor 3 "rb"   (шасси Strafer)
 *                 Servo 0 "gate" (шлюз), Servo 1 "turret" (поворот турели)
 *                 I2C bus 0 "imu" (встроенный), I2C bus 1 "color" (REV Color Sensor V3)
 *                 USB "limelight" (Limelight 3A на турели, pipeline 0 = AprilTag 36h11)
 *   Expansion Hub Motor 0 "intake" (интейк + ролик R1), Motor 1 "flywheel" (энкодер обязателен)
 *
 * Турель: серва 2000-0025-0003 (300° в стандартном режиме) с латунной шестернёй 48 зуб.
 * крутит венец 190 зуб. → 1° сервы = 0,253° турели, весь ход сервы = 75,8° турели.
 * Программно турель ограничена ±30° — дальше щёки задевают боковые стенки.
 *
 * Перед первым запуском поставьте робота на подставку и проверьте направления:
 * интейк тянет мяч ВНУТРЬ, флайвил крутит мяч ВВЕРХ по капоту, турель при +1° поворачивает влево.
 */
@TeleOp(name = "Shmel TeleOp v3", group = "Shmel")
public class ShmelTeleOp extends LinearOpMode {

    // ---- флайвил и шлюз ----
    static final double TICKS_PER_REV_FLY = 28.0;      // 5203-2402-0001: 28 имп/об на валу (1:1)
    static double flyRpm = 3000.0;
    static final double FLY_READY_TOL = 0.03;           // ±3% — можно стрелять
    static final double GATE_CLOSED = 0.15;             // лопатка над мячом №1
    static final double GATE_OPEN = 0.65;               // лопатка ушла за капот
    static final double GATE_OPEN_MS = 120;             // на один мяч

    // ---- турель ----
    static final double TURRET_DEG_PER_SERVO = 300.0 * 48.0 / 190.0;   // 75.8° на весь ход сервы
    static final double TURRET_LIMIT = 30.0;            // ±30°
    static final double TURRET_CENTER = 0.50;           // позиция сервы при турели «прямо назад»
    static final double AIM_KP = 0.6;                   // доля ошибки tx, исправляемая за цикл
    static final double AIM_LOCK_DEG = 1.5;             // цель «в прицеле»
    static final double MANUAL_DEG_PER_S = 90.0;

    // ---- интейк и счёт мячей ----
    static final double INTAKE_POWER = 0.9;
    static final double BALL_PRESENT_MM = 35;           // датчик в колене видит мяч №2
    static final int MAX_BALLS = 4;                     // G407

    DcMotorEx lf, lb, rf, rb, intake, flywheel;
    Servo gate, turret;
    DistanceSensor color;
    Limelight3A limelight;
    IMU imu;
    List<LynxModule> hubs;

    int balls = 4;                // предзагрузка 4 POLLEN
    boolean ballSeen = true;
    double turretDeg = 0;         // текущий угол турели относительно робота
    double fieldTargetDeg = Double.NaN;   // направление на цель в поле (запоминается по камере)
    boolean autoAim = false, wasReady = false;

    @Override
    public void runOpMode() {
        lf = hardwareMap.get(DcMotorEx.class, "lf");
        lb = hardwareMap.get(DcMotorEx.class, "lb");
        rf = hardwareMap.get(DcMotorEx.class, "rf");
        rb = hardwareMap.get(DcMotorEx.class, "rb");
        intake = hardwareMap.get(DcMotorEx.class, "intake");
        flywheel = hardwareMap.get(DcMotorEx.class, "flywheel");
        gate = hardwareMap.get(Servo.class, "gate");
        turret = hardwareMap.get(Servo.class, "turret");
        color = hardwareMap.get(DistanceSensor.class, "color");
        limelight = hardwareMap.get(Limelight3A.class, "limelight");
        imu = hardwareMap.get(IMU.class, "imu");
        hubs = hardwareMap.getAll(LynxModule.class);

        lf.setDirection(DcMotorSimple.Direction.REVERSE);
        lb.setDirection(DcMotorSimple.Direction.REVERSE);
        for (DcMotorEx m : new DcMotorEx[]{lf, lb, rf, rb}) m.setZeroPowerBehavior(DcMotor.ZeroPowerBehavior.BRAKE);
        intake.setDirection(DcMotorSimple.Direction.FORWARD);
        flywheel.setMode(DcMotor.RunMode.RUN_USING_ENCODER);
        flywheel.setZeroPowerBehavior(DcMotor.ZeroPowerBehavior.FLOAT);

        imu.initialize(new IMU.Parameters(new RevHubOrientationOnRobot(
                RevHubOrientationOnRobot.LogoFacingDirection.RIGHT,
                RevHubOrientationOnRobot.UsbFacingDirection.UP)));   // Control Hub на правой стенке
        imu.resetYaw();
        limelight.pipelineSwitch(0);
        limelight.start();
        gate.setPosition(GATE_CLOSED);
        setTurret(0);

        telemetry.addLine("ШМЕЛЬ v3 готов. Турель в центре, шлюз закрыт.");
        telemetry.update();
        waitForStart();

        boolean flyOn = false, lastA = false, lastX = false, lastRB = false, lastUp = false, lastDown = false;
        ElapsedTime gateTimer = new ElapsedTime(), loop = new ElapsedTime();
        boolean gateOpen = false;

        while (opModeIsActive()) {
            double dt = Math.min(loop.seconds(), 0.1);
            loop.reset();
            double heading = imu.getRobotYawPitchRollAngles().getYaw(AngleUnit.DEGREES);

            // ---------------- шасси (mecanum, относительно робота) ----------------
            double k = gamepad1.left_bumper ? 0.35 : 1.0;
            double y = -gamepad1.left_stick_y * k, x = gamepad1.left_stick_x * k * 1.1, r = gamepad1.right_stick_x * k;
            double d = Math.max(Math.abs(y) + Math.abs(x) + Math.abs(r), 1);
            lf.setPower((y + x + r) / d);
            lb.setPower((y - x + r) / d);
            rf.setPower((y - x - r) / d);
            rb.setPower((y + x - r) / d);

            // ---------------- счёт мячей и интейк ----------------
            boolean seen = color.getDistance(DistanceUnit.MM) < BALL_PRESENT_MM;
            if (seen && !ballSeen) balls = Math.min(MAX_BALLS, balls + 1);   // новый мяч пришёл на R1
            ballSeen = seen;
            if (gamepad1.left_trigger > 0.3) intake.setPower(-INTAKE_POWER);          // реверс всегда можно
            else if (gamepad1.right_trigger > 0.3 && balls < MAX_BALLS) intake.setPower(INTAKE_POWER);
            else if (gateOpen) intake.setPower(INTAKE_POWER);                          // подача при выстреле
            else intake.setPower(0);
            if (gamepad1.back) balls = 0;                                              // сброс счётчика

            // ---------------- флайвил ----------------
            if (gamepad2.a && !lastA) flyOn = true;
            if (gamepad2.b) flyOn = false;
            if (gamepad2.dpad_up && !lastUp) flyRpm = Math.min(6000, flyRpm + 100);
            if (gamepad2.dpad_down && !lastDown) flyRpm = Math.max(1000, flyRpm - 100);
            lastA = gamepad2.a; lastUp = gamepad2.dpad_up; lastDown = gamepad2.dpad_down;
            flywheel.setVelocity(flyOn ? flyRpm * TICKS_PER_REV_FLY / 60.0 : 0);
            double rpm = flywheel.getVelocity() * 60.0 / TICKS_PER_REV_FLY;
            boolean flyReady = flyOn && Math.abs(rpm - flyRpm) < flyRpm * FLY_READY_TOL;

            // ---------------- турель: ручной режим, автоприцел, удержание по гироскопу ----------------
            if (gamepad2.x && !lastX) { autoAim = !autoAim; fieldTargetDeg = Double.NaN; }
            lastX = gamepad2.x;
            double tx = Double.NaN;
            LLResult res = limelight.getLatestResult();
            if (res != null && res.isValid()) tx = res.getTx();          // камера на турели: tx — ошибка турели

            if (gamepad2.left_bumper) { autoAim = false; turretDeg = 0; }
            else if (Math.abs(gamepad2.right_stick_x) > 0.1) {
                autoAim = false;
                turretDeg -= gamepad2.right_stick_x * MANUAL_DEG_PER_S * dt;
            } else if (autoAim) {
                if (!Double.isNaN(tx)) {
                    turretDeg -= AIM_KP * tx;                              // довернуть на цель
                    fieldTargetDeg = heading + turretDeg - tx;           // запомнить направление в поле
                } else if (!Double.isNaN(fieldTargetDeg)) {
                    turretDeg = fieldTargetDeg - heading;                // цель не видно: держим по IMU
                }
            }
            setTurret(turretDeg);
            boolean locked = !autoAim || (!Double.isNaN(tx) && Math.abs(tx) < AIM_LOCK_DEG);
            boolean ready = flyReady && locked && balls > 0;

            // ---------------- шлюз: 1 мяч на нажатие, только по готовности ----------------
            if (gamepad2.right_bumper && !lastRB && ready && !gateOpen) {
                gate.setPosition(GATE_OPEN);
                gateOpen = true;
                gateTimer.reset();
            }
            lastRB = gamepad2.right_bumper;
            if (gateOpen && gateTimer.milliseconds() > GATE_OPEN_MS) {
                gate.setPosition(GATE_CLOSED);
                gateOpen = false;
                balls = Math.max(0, balls - 1);
            }

            // ---------------- готовность: вибрация и цвет хабов ----------------
            if (ready && !wasReady) gamepad2.rumble(200);
            wasReady = ready;
            int c = ready ? Color.GREEN : (flyOn ? Color.YELLOW : Color.BLUE);
            for (LynxModule h : hubs) h.setConstant(c);

            telemetry.addData("Мячей", balls);
            telemetry.addData("Флайвил", "%.0f / %.0f об/мин %s", rpm, flyRpm, flyReady ? "ГОТОВ" : "");
            telemetry.addData("Турель", "%.1f° %s", turretDeg, autoAim ? (locked ? "ЦЕЛЬ" : "ищет") : "ручная");
            telemetry.addData("tx", Double.isNaN(tx) ? "—" : String.format("%.1f°", tx));
            telemetry.addData("Курс", "%.1f°", heading);
            telemetry.update();
        }
        limelight.stop();
    }

    /** угол турели относительно робота (−30…+30°) → позиция сервы */
    void setTurret(double deg) {
        turretDeg = Range.clip(deg, -TURRET_LIMIT, TURRET_LIMIT);
        turret.setPosition(Range.clip(TURRET_CENTER + turretDeg / TURRET_DEG_PER_SERVO, 0, 1));
    }
}

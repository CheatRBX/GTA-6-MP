package org.firstinspires.ftc.teamcode;

import com.qualcomm.hardware.limelightvision.LLResult;
import com.qualcomm.hardware.limelightvision.Limelight3A;
import com.qualcomm.robotcore.eventloop.opmode.LinearOpMode;
import com.qualcomm.robotcore.eventloop.opmode.TeleOp;
import com.qualcomm.robotcore.hardware.DcMotor;
import com.qualcomm.robotcore.hardware.DcMotorEx;
import com.qualcomm.robotcore.hardware.DcMotorSimple;
import com.qualcomm.robotcore.hardware.DistanceSensor;
import com.qualcomm.robotcore.hardware.NormalizedColorSensor;
import com.qualcomm.robotcore.hardware.Servo;
import com.qualcomm.robotcore.util.ElapsedTime;

import org.firstinspires.ftc.robotcore.external.navigation.DistanceUnit;

/**
 * «ШМЕЛЬ» — TeleOp для FTC BIOBUZZ 2026-27.
 *
 * Конфигурация (Driver Hub → Configure Robot), имена должны совпадать:
 *   Control Hub   Motor 0 "lf", Motor 1 "lb", Motor 2 "rf", Motor 3 "rb"   (шасси Strafer)
 *                 Servo 0 "gate"                                         (шлюз)
 *                 I2C bus 1 "color" (REV Color Sensor V3)
 *                 USB "limelight" (Limelight 3A, pipeline 0 = AprilTag 36h11)
 *   Expansion Hub Motor 0 "intake", Motor 1 "conveyor", Motor 2 "flywheel" (энкодер обязателен)
 *
 * Перед первым запуском поставьте робота на подставку (колёса в воздухе) и проверьте
 * направления: интейк и конвейер тянут мяч ВНУТРЬ, флайвил крутит мяч вверх по капоту.
 * Если направление обратное — поменяйте FORWARD/REVERSE ниже.
 */
@TeleOp(name = "Shmel TeleOp", group = "Shmel")
public class ShmelTeleOp extends LinearOpMode {

    // ---- настройки (подбираются на поле) ----
    static final double TICKS_PER_REV_FLY = 28.0;      // 5203-2402-0001: 28 имп/об на валу (1:1)
    static double flyRpm = 3000.0;                      // стартовая скорость флайвила
    static final double FLY_READY_TOL = 0.04;           // ±4% — можно стрелять
    static final double GATE_CLOSED = 0.15;             // палец поднят (держит мяч №1)
    static final double GATE_OPEN = 0.40;               // палец под рампой (~75°)
    static final double GATE_OPEN_MS = 120;             // сколько держать открытым на 1 мяч
    static final double INTAKE_POWER = 0.9;
    static final double CONVEYOR_POWER = 0.8;
    static final double AIM_KP = 0.02;                  // автонаведение: мощность поворота на 1° tx
    static final double BALL_PRESENT_MM = 40;           // датчик видит мяч ближе этого

    DcMotorEx lf, lb, rf, rb, intake, conveyor, flywheel;
    Servo gate;
    NormalizedColorSensor color;
    Limelight3A limelight;

    int ballsInside = 4;        // предзагрузка 4 POLLEN
    boolean lastSeen = false;

    @Override
    public void runOpMode() {
        lf = hardwareMap.get(DcMotorEx.class, "lf");
        lb = hardwareMap.get(DcMotorEx.class, "lb");
        rf = hardwareMap.get(DcMotorEx.class, "rf");
        rb = hardwareMap.get(DcMotorEx.class, "rb");
        intake = hardwareMap.get(DcMotorEx.class, "intake");
        conveyor = hardwareMap.get(DcMotorEx.class, "conveyor");
        flywheel = hardwareMap.get(DcMotorEx.class, "flywheel");
        gate = hardwareMap.get(Servo.class, "gate");
        color = hardwareMap.get(NormalizedColorSensor.class, "color");
        limelight = hardwareMap.get(Limelight3A.class, "limelight");

        lf.setDirection(DcMotorSimple.Direction.REVERSE);
        lb.setDirection(DcMotorSimple.Direction.REVERSE);
        for (DcMotorEx m : new DcMotorEx[]{lf, lb, rf, rb}) {
            m.setZeroPowerBehavior(DcMotor.ZeroPowerBehavior.BRAKE);
            m.setMode(DcMotor.RunMode.RUN_WITHOUT_ENCODER);
        }
        intake.setDirection(DcMotorSimple.Direction.FORWARD);
        conveyor.setDirection(DcMotorSimple.Direction.FORWARD);
        flywheel.setDirection(DcMotorSimple.Direction.FORWARD);
        flywheel.setZeroPowerBehavior(DcMotor.ZeroPowerBehavior.FLOAT);
        flywheel.setMode(DcMotor.RunMode.RUN_USING_ENCODER);

        gate.setPosition(GATE_CLOSED);
        limelight.pipelineSwitch(0);
        limelight.start();

        telemetry.addLine("ШМЕЛЬ готов. Нажмите START.");
        telemetry.update();
        waitForStart();

        boolean flyOn = false;
        boolean prevUp = false, prevDown = false, prevFire = false;
        ElapsedTime gateTimer = new ElapsedTime();
        boolean gateOpen = false;

        while (opModeIsActive()) {
            // ---------- шасси (gamepad1) ----------
            double y = -gamepad1.left_stick_y;
            double x = gamepad1.left_stick_x * 1.1;
            double turn = gamepad1.right_stick_x;

            LLResult r = limelight.getLatestResult();
            boolean target = r != null && r.isValid();
            if (gamepad2.x && target) {                     // автонаведение на AprilTag CELL
                turn = clamp(r.getTx() * AIM_KP, -0.4, 0.4);
            }
            double scale = gamepad1.left_bumper ? 0.4 : 1.0;
            double d = Math.max(Math.abs(y) + Math.abs(x) + Math.abs(turn), 1.0);
            lf.setPower(scale * (y + x + turn) / d);
            lb.setPower(scale * (y - x + turn) / d);
            rf.setPower(scale * (y - x - turn) / d);
            rb.setPower(scale * (y + x - turn) / d);

            // ---------- счёт мячей датчиком цвета ----------
            boolean seen = ((DistanceSensor) color).getDistance(DistanceUnit.MM) < BALL_PRESENT_MM;
            if (seen && !lastSeen && gamepad1.right_trigger > 0.2) ballsInside = Math.min(4, ballsInside + 1);
            lastSeen = seen;
            boolean full = ballsInside >= 4;

            // ---------- интейк и конвейер ----------
            boolean firing = gateOpen;
            if (gamepad1.left_trigger > 0.2) {              // выплюнуть (и NECTAR, и лишний 5-й мяч)
                intake.setPower(-INTAKE_POWER);
                conveyor.setPower(-CONVEYOR_POWER);
            } else if (gamepad1.right_trigger > 0.2 && !full) {
                intake.setPower(INTAKE_POWER);
                conveyor.setPower(CONVEYOR_POWER);
            } else if (firing || gamepad2.right_bumper) {
                intake.setPower(0);
                conveyor.setPower(CONVEYOR_POWER);          // конвейер подаёт мяч №1 в флайвил
            } else {
                intake.setPower(full && gamepad1.right_trigger > 0.2 ? -0.3 : 0); // полный — отталкиваем 5-й
                conveyor.setPower(0);
            }

            // ---------- флайвил (gamepad2) ----------
            if (gamepad2.a) flyOn = true;
            if (gamepad2.b) flyOn = false;
            if (gamepad2.dpad_up && !prevUp) flyRpm += 100;
            if (gamepad2.dpad_down && !prevDown) flyRpm -= 100;
            prevUp = gamepad2.dpad_up;
            prevDown = gamepad2.dpad_down;
            double targetTps = flyRpm / 60.0 * TICKS_PER_REV_FLY;
            flywheel.setVelocity(flyOn ? targetTps : 0);
            double v = flywheel.getVelocity();
            boolean ready = flyOn && Math.abs(v - targetTps) < targetTps * FLY_READY_TOL;

            // ---------- выстрел: 1 мяч на нажатие ----------
            boolean fire = gamepad2.right_bumper;
            if (fire && !prevFire && ready && !gateOpen) {
                gate.setPosition(GATE_OPEN);
                gateOpen = true;
                gateTimer.reset();
            }
            prevFire = fire;
            if (gateOpen && gateTimer.milliseconds() > GATE_OPEN_MS) {
                gate.setPosition(GATE_CLOSED);
                gateOpen = false;
                ballsInside = Math.max(0, ballsInside - 1);
            }

            telemetry.addData("Флайвил", "%.0f / %.0f об/мин %s", v / TICKS_PER_REV_FLY * 60, flyRpm, ready ? "ГОТОВ" : "");
            telemetry.addData("Мячей внутри", "%d / 4 %s", ballsInside, full ? "(ПОЛНЫЙ)" : "");
            telemetry.addData("AprilTag", target ? String.format("tx=%.1f° ty=%.1f°", r.getTx(), r.getTy()) : "не виден");
            telemetry.update();
        }
        limelight.stop();
    }

    static double clamp(double v, double lo, double hi) {
        return Math.max(lo, Math.min(hi, v));
    }
}

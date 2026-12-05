function run_platemo_validation()
    method = getenv('BATTERY_METHOD');
    extra = str2double(getenv('BATTERY_EXTRA'));
    output = getenv('BATTERY_OUTPUT');
    mode = getenv('BATTERY_MODE');
    root = fileparts(fileparts(fileparts(mfilename('fullpath'))));
    upstream = fullfile(root, 'upstream', 'platemo-e2d58cb', 'PlatEMO', 'Algorithms');
    stats = fullfile(getenv('OCTAVE_HOME'), 'share', 'octave', 'packages', 'statistics-1.4.1');
    addpath(fullfile(upstream, 'Utility functions'));
    addpath(fullfile(upstream, 'Multi-objective optimization', method));
    addpath(stats, '-end');
    addpath(fileparts(mfilename('fullpath')), '-begin');
    assert(any(strcmp(method, {'DISK','PIMD'})) && extra >= 1);
    rand('state', 192583);
    randn('state', 192583);
    global battery_problem;
    x = dlmread(fullfile(output,'initial.csv'), ',');
    if strcmp(mode, 'toy')
        x(:,7:8) = toy(x(:,1:6), 0);
        evalFcn = @toy;
    else
        evalFcn = @(p,k) dfn(p,k,root,output);
    end
    assert(isequal(size(x), [16 8]));
    battery_problem = BatteryProblem(x, extra, evalFcn);
    algorithm = feval(method);
    tic;
    algorithm.Solve(battery_problem);
    elapsed = toc;
    assert(battery_problem.FE == battery_problem.maxFE, 'Budget not used');
    dlmwrite(fullfile(output,'trajectory.csv'), battery_problem.ledger, 'precision', '%.17g');
    dlmwrite(fullfile(output,'batches.csv'), battery_problem.batchSizes);
    fprintf('PASS %s %s: %d points, %.2f seconds\n', method, mode, battery_problem.FE, elapsed);
end

function y = toy(x, ~)
    cross = mean((x(:,2:end) - .5).^2, 2);
    y = [(.003 + .06 * (x(:,1).^2 + cross))/.1, .012 + .6 * ((1-x(:,1)).^2 + cross)];
end

function y = dfn(x, k, root, output)
    py = '/home/wang/miniconda3/envs/kitty/bin/python';
    worker = fullfile(root, 'scripts', 'platemo_dfn.py');
    cmd = sprintf('"%s" -B "%s" "%s" %d %s', py, worker, output, k, sprintf(' %.17g', x));
    [status,text] = system(cmd);
    if status ~= 0
        error('Battery:DFN', '%s', text);
    end
    y = sscanf(strtrim(text),'%f')';
    assert(isequal(size(y),[1 2]));
end

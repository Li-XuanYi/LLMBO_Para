classdef BatteryArchive
    properties
        decs
        objs
    end
    methods
        function obj = BatteryArchive(decs, objs)
            obj.decs = decs;
            obj.objs = objs;
        end
        function n = length(obj)
            n = rows(obj.decs);
        end
        function out = isempty(obj)
            out = isempty(obj.decs);
        end
        function out = subsref(obj, idx)
            if strcmp(idx(1).type, '()')
                pick = idx(1).subs{1};
                out = BatteryArchive(obj.decs(pick,:), obj.objs(pick,:));
                if numel(idx) > 1
                    out = subsref(out, idx(2:end));
                end
            else
                out = builtin('subsref', obj, idx);
            end
        end
        function out = horzcat(varargin)
            out = BatteryArchive(zeros(0,6), zeros(0,2));
            for i = 1:nargin
                part = varargin{i};
                if ~isempty(part)
                    assert(isa(part, 'BatteryArchive'));
                    out.decs = [out.decs; part.decs];
                    out.objs = [out.objs; part.objs];
                end
            end
        end
    end
end
